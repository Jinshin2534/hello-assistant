"""黒板: 会話の地図（問い・答え・論点の木・議事録・資料）と、ユーザーが画面で指しているものを置く共有の場所。

人は画面（screen.py）でこれを見て、アシスタントは board_context() の文字でこれを読む。
地図を書き換えるのは裏方の書記（scribe.py）。ここは状態と純粋な計算だけを持つ。
形は docs/research_note_taking.md の調べ（板書のめあて、コーネル式、空・雨・傘、IBIS、議事録）に沿う。
"""
import json
import re
import threading
import time

# 論点の種類（IBIS の「問い・案・賛否」に、事実と解釈の区別などを足したもの）と画面での呼び名
KINDS = {
    "question": "問い",
    "idea": "案",
    "fact": "事実",
    "view": "解釈",
    "premise": "前提",
    "pro": "賛成",
    "con": "反対",
    "risk": "不確か",
}
BY = ("user", "ai", "doc")
STATUS = ("open", "settled", "parked")
MAX_NODES = 24
MAX_MINUTES = 12  # 決まったこと・やること・保留、それぞれの上限
MAX_RESOURCES = 30
MAX_LINES = 60
FOCUS_FRESH_SEC = 20  # 指してからこの秒数のうちに話したら「これ」はそれのこと


def _txt(x, n):
    return str(x or "").strip()[:n]


def merge_map(old_nodes, update, line_ids=()):
    """書記が出した新しい地図を整える。ピン留めは残し、木の親の誤り（ない親・輪）を外す。

    update: {"nodes": [{id,label,kind,by,parent,status,lines}], "edges": [{a,b,label}]}
    返り値: (nodes, edges)。前の地図になかった項目、ラベルが変わった項目は new=True。
    """
    old = {n["id"]: n for n in old_nodes}
    pinned = {i: n for i, n in old.items() if n.get("pinned")}
    valid_lines = set(line_ids)
    nodes, seen = [], set()
    for n in update.get("nodes", []):
        if not isinstance(n, dict):
            continue
        nid, label = _txt(n.get("id"), 24), _txt(n.get("label"), 40)
        if not nid or not label or nid in seen:
            continue
        seen.add(nid)
        prev = old.get(nid)
        nodes.append({
            "id": nid, "label": label,
            "kind": n.get("kind") if n.get("kind") in KINDS else "idea",
            # 誰が出したかは変えない（前の地図にあれば前のまま）
            "by": prev["by"] if prev else (n.get("by") if n.get("by") in BY else "ai"),
            "parent": _txt(n.get("parent"), 24) or None,
            "status": n.get("status") if n.get("status") in STATUS else "open",
            "lines": [l for l in n.get("lines", []) if isinstance(l, int) and l in valid_lines][:6],
            "pinned": nid in pinned,
            "new": prev is None or prev["label"] != label,
        })
    for nid, n in pinned.items():  # 書記が消してもピン留めは残す
        if nid not in seen:
            nodes.append(dict(n, new=False))
            seen.add(nid)
    nodes = nodes[:MAX_NODES + len(pinned)]
    ids = {n["id"] for n in nodes}
    parent = {n["id"]: n["parent"] if n["parent"] in ids and n["parent"] != n["id"] else None for n in nodes}
    for nid in parent:  # 親をたどって自分に戻る輪は切る
        seen_up, cur = {nid}, parent[nid]
        while cur:
            if cur in seen_up:
                parent[nid] = None
                break
            seen_up.add(cur)
            cur = parent[cur]
    for n in nodes:
        n["parent"] = parent[n["id"]]
    edges = [
        {"a": str(e["a"]), "b": str(e["b"]), "label": _txt(e.get("label"), 12)}
        for e in update.get("edges", [])
        if isinstance(e, dict) and str(e.get("a")) in ids and str(e.get("b")) in ids and e.get("a") != e.get("b")
    ]
    return nodes, edges


def merge_minutes(old, new, key):
    """議事録の欄（決まったこと・やること・保留）は消さずに足していく。同じ内容は後のほうで上書き。"""
    out = {_txt(x.get(key), 60): x for x in old if isinstance(x, dict) and x.get(key)}
    for x in new or []:
        if isinstance(x, dict) and _txt(x.get(key), 60):
            k = _txt(x.get(key), 60)
            out[k] = {kk: _txt(v, 60) for kk, v in x.items() if isinstance(v, (str, int, float))} | {key: k}
    return list(out.values())[-MAX_MINUTES:]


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
    if state.get("goal"):
        out.append(f"いまの問い: {state['goal']}")
    for k, name in (("answer", "いまの答え"), ("why", "理由"), ("next", "次の一手")):
        if state.get(k):
            out.append(f"{name}: {state[k]}")
    if state.get("nodes"):
        out.append("論点: " + " / ".join(
            f"{n['label']}（{KINDS.get(n['kind'], '')}{'・ピン留め' if n.get('pinned') else ''}）" for n in state["nodes"]))
    if state.get("decisions"):
        out.append("決まったこと: " + " / ".join(d["what"] for d in state["decisions"]))
    if state.get("todos"):
        out.append("やること: " + " / ".join(
            t["what"] + "".join(f"（{t[k]}）" for k in ("who", "due") if t.get(k)) for t in state["todos"]))
    if state.get("parked"):
        out.append("保留: " + " / ".join(p["what"] for p in state["parked"]))
    if state.get("resources"):
        out.append("資料: " + " / ".join(r["title"] for r in state["resources"][-6:]))
    f = state.get("focus")
    if f and now - f["at"] < FOCUS_FRESH_SEC:
        out.append(f"ユーザーがいまカーソルで指しているもの: 「{f['label']}」（{f['type']}）")
    return "\n".join(out)


EMPTY = {"goal": "", "answer": "", "why": "", "next": "", "nodes": [], "edges": [],
         "decisions": [], "todos": [], "parked": [], "resources": [], "lines": [], "focus": None}


class Board:
    """スレッドから安全に読み書きでき、変わるたびに画面へ知らせる。"""

    def __init__(self, path=None):
        self.path = path
        self.lock = threading.Condition()
        self.version = 0
        self.next_line = 1
        self.state = json.loads(json.dumps(EMPTY)) | {"status": "", "scribing": False}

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
            line = {"n": self.next_line, "who": who, "text": text, "at": time.time()}
            self.next_line += 1
            self.state["lines"] = (self.state["lines"] + [line])[-MAX_LINES:]
            self._changed()

    def set(self, **kw):
        with self.lock:
            self.state.update(kw)
            self._changed()

    def apply_map(self, u):
        with self.lock:
            st = self.state
            nodes, edges = merge_map(st["nodes"], u, [l["n"] for l in st["lines"]])
            st.update(nodes=nodes, edges=edges)
            for k in ("goal", "answer", "why", "next"):
                if _txt(u.get(k), 200):
                    st[k] = _txt(u.get(k), 200)
            st["decisions"] = merge_minutes(st["decisions"], u.get("decisions"), "what")
            st["todos"] = merge_minutes(st["todos"], u.get("todos"), "what")
            st["parked"] = merge_minutes(st["parked"], u.get("parked"), "what")
            # 保留から決まったことに移ったものは保留から外す
            done = {d["what"] for d in st["decisions"]}
            st["parked"] = [p for p in st["parked"] if p["what"] not in done]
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
            self.state.update(json.loads(json.dumps(EMPTY)))
            self._changed()

    def context(self):
        with self.lock:
            return board_context(self.state, time.time())
