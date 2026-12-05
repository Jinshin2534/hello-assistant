"""黒板: 会話の地図（要約・論点・資料）と、ユーザーが画面で指しているものを置く共有の場所。

人は画面（screen.py）でこれを見て、アシスタントは board_context() の文字でこれを読む。
地図を書き換えるのは裏方の書記（scribe.py）。ここは状態と純粋な計算だけを持つ。
"""
import json
import re
import threading
import time

# 地図の項目の種類と、画面での呼び名
KINDS = {
    "topic": "話題",
    "idea": "アイデア",
    "premise": "前提",
    "uncertain": "不確か",
    "disagree": "食い違い",
    "fact": "事実",
    "todo": "やること",
}
MAX_NODES = 24
MAX_RESOURCES = 30
MAX_LINES = 60
FOCUS_FRESH_SEC = 20  # 指してからこの秒数のうちに話したら「これ」はそれのこと


def merge_map(old_nodes, update):
    """書記が出した新しい地図に、ピン留めされた項目を残して合わせる。

    update: {"summary", "nodes": [{id,label,kind,by}], "edges": [{a,b,label}]}
    返り値: (summary, nodes, edges)
    """
    pinned = {n["id"]: n for n in old_nodes if n.get("pinned")}
    nodes, seen = [], set()
    for n in update.get("nodes", []):
        nid = str(n.get("id", "")).strip()
        label = str(n.get("label", "")).strip()
        if not nid or not label or nid in seen:
            continue
        seen.add(nid)
        nodes.append({
            "id": nid, "label": label[:40],
            "kind": n.get("kind") if n.get("kind") in KINDS else "topic",
            "by": "user" if n.get("by") == "user" else "ai",
            "pinned": nid in pinned,
        })
    for nid, n in pinned.items():  # 書記が消してもピン留めは残す
        if nid not in seen:
            nodes.append(n)
            seen.add(nid)
    nodes = nodes[:MAX_NODES + len(pinned)]
    ids = {n["id"] for n in nodes}
    edges = [
        {"a": str(e["a"]), "b": str(e["b"]), "label": str(e.get("label", ""))[:12]}
        for e in update.get("edges", [])
        if isinstance(e, dict) and str(e.get("a")) in ids and str(e.get("b")) in ids and e.get("a") != e.get("b")
    ]
    return str(update.get("summary", "")).strip(), nodes, edges


_LINKS = re.compile(r"Links:\s*(\[.*?\])\s*(?:\n|$)", re.S)


def resources_from_tool(name, data):
    """Web 検索・ページ読み込みの入出力から資料（題名と URL）を取り出す。"""
    if name == "WebFetch" and isinstance(data, dict) and data.get("url"):
        return [{"title": data.get("url"), "url": data["url"], "via": "読んだページ"}]
    if name == "WebSearch" and isinstance(data, str):
        m = _LINKS.search(data)
        if not m:
            return []
        try:
            links = json.loads(m.group(1))
        except json.JSONDecodeError:
            return []
        return [{"title": str(l.get("title") or l["url"])[:80], "url": l["url"], "via": "検索"}
                for l in links[:3] if isinstance(l, dict) and l.get("url")]
    return []


def board_context(state, now):
    """アシスタントに渡す、いま画面に出ているもの（文字）。"""
    out = []
    if state.get("summary"):
        out.append(f"要約: {state['summary']}")
    if state.get("nodes"):
        out.append("地図の項目: " + " / ".join(
            f"{n['label']}（{KINDS[n['kind']]}{'・ピン留め' if n.get('pinned') else ''}）" for n in state["nodes"]))
    if state.get("resources"):
        out.append("資料: " + " / ".join(r["title"] for r in state["resources"][-6:]))
    f = state.get("focus")
    if f and now - f["at"] < FOCUS_FRESH_SEC:
        out.append(f"ユーザーがいまカーソルで指しているもの: 「{f['label']}」（{f['type']}）")
    return "\n".join(out)


class Board:
    """スレッドから安全に読み書きでき、変わるたびに画面へ知らせる。"""

    def __init__(self, path=None):
        self.path = path
        self.lock = threading.Condition()
        self.version = 0
        self.state = {"summary": "", "nodes": [], "edges": [], "resources": [], "lines": [],
                      "focus": None, "status": "", "scribing": False}

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps(self.state)), self.version

    def _changed(self):
        self.version += 1
        self.lock.notify_all()
        if self.path:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps(self.state, ensure_ascii=False, indent=1))
            except OSError:
                pass

    def wait(self, version, timeout=15):
        """version より新しくなるまで待つ（画面への配信用）。"""
        with self.lock:
            self.lock.wait_for(lambda: self.version > version, timeout=timeout)
            return self.version

    def say(self, who, text):
        with self.lock:
            self.state["lines"] = (self.state["lines"] + [{"who": who, "text": text, "at": time.time()}])[-MAX_LINES:]
            self._changed()

    def set(self, **kw):
        with self.lock:
            self.state.update(kw)
            self._changed()

    def apply_map(self, update):
        with self.lock:
            s, n, e = merge_map(self.state["nodes"], update)
            self.state.update(summary=s or self.state["summary"], nodes=n, edges=e)
            self._changed()

    def add_resources(self, items):
        with self.lock:
            have = {r["url"] for r in self.state["resources"]}
            new = []
            for r in items:
                if r["url"] not in have:
                    have.add(r["url"])
                    new.append(dict(r, at=time.time()))
            if new:
                self.state["resources"] = (self.state["resources"] + new)[-MAX_RESOURCES:]
                self._changed()

    def point(self, type_, label):
        with self.lock:
            self.state["focus"] = {"type": type_, "label": str(label)[:80], "at": time.time()} if label else None
            self._changed()

    def toggle_pin(self, nid):
        with self.lock:
            for n in self.state["nodes"]:
                if n["id"] == nid:
                    n["pinned"] = not n.get("pinned")
                    self._changed()
                    return

    def clear(self):
        with self.lock:
            self.state.update(summary="", nodes=[], edges=[], resources=[], lines=[], focus=None)
            self._changed()

    def context(self):
        with self.lock:
            return board_context(self.state, time.time())
