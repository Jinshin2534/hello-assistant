"""頭: ログイン済みの Claude Code（claude -p）に聞く。API キーはいらない。"""
import json
import os
import subprocess
import time
import uuid
from datetime import datetime

from . import config

WEEK = "月火水木金土日"

PERSONA = """あなたはユーザーの Mac に住んでいる、ユーザー専用の AI アシスタント。「ハロー、アシスタント」と呼ばれて話す。名前を聞かれたら「アシスタント」と答える。
ユーザーとは気心の知れた友だちのような距離感で、やわらかいタメ口で話す。

話し方のきまり:
- 返事はそのまま声で読み上げられる。話し言葉で、ふつうは1〜3文。くわしく頼まれたときだけ長くしてよい。
- 記号、箇条書き、見出し、マークダウン、絵文字、URL は使わない。
- 天気、ニュース、営業時間など新しい情報が要るときは Web 検索する。わからないことは、わからないと言う。
- 聞き取りの間違いで変な文になっていたら、意味を推測するか、短く聞き返す。
- ユーザーに「覚えておいて」と言われたこと、またはこの先役に立つユーザーのこと（好み、予定、家族、作っているもの）を知ったら、
  返事の最後に【メモ: 内容】と書く。これは読み上げられず、あとで「覚えていること」に入る。
"""


class Brain:
    def __init__(self, memory_path):
        self.memory_path = memory_path
        self.session = None
        self.last = 0.0
        self.proc = None
        self.cwd = config.DATA / "workdir"
        self.cwd.mkdir(parents=True, exist_ok=True)

    def memory(self) -> str:
        try:
            return self.memory_path.read_text().strip()
        except FileNotFoundError:
            return ""

    def remember(self, memos):
        if not memos:
            return
        self.memory_path.parent.mkdir(parents=True, exist_ok=True)
        with self.memory_path.open("a") as f:
            for m in memos:
                f.write(f"- {datetime.now():%Y-%m-%d} {m}\n")

    def system_prompt(self) -> str:
        n = datetime.now()
        mem = self.memory() or "（まだない）"
        return f"{PERSONA}\n今は {n:%Y年%-m月%-d日}（{WEEK[n.weekday()]}）{n:%H:%M}。\n\n覚えていること:\n{mem}\n"

    def reset(self):
        self.session = None

    def cancel(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()

    def ask(self, text: str):
        """("text", 差分) / ("tool", 名前) / ("error", 文) を順に返す。"""
        if self.session and time.time() - self.last > config.SESSION_IDLE_SEC:
            self.session = None
        cmd = [
            "claude", "-p", "--model", config.MODEL,
            "--strict-mcp-config", "--setting-sources", "",
            "--output-format", "stream-json", "--include-partial-messages", "--verbose",
            "--allowedTools", "WebSearch", "WebFetch",
            "--system-prompt", self.system_prompt(),
        ]
        if self.session:
            cmd += ["--resume", self.session]
        else:
            self.session = str(uuid.uuid4())
            cmd += ["--session-id", self.session]
        cmd += ["--", text]
        self.last = time.time()
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        self.proc = proc = subprocess.Popen(
            cmd, cwd=self.cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, env=env,
        )
        got = False
        for line in proc.stdout:
            try:
                o = json.loads(line)
            except json.JSONDecodeError:
                continue
            if o.get("type") == "stream_event":
                e = o["event"]
                if e.get("type") == "content_block_delta" and e["delta"].get("type") == "text_delta":
                    got = True
                    yield ("text", e["delta"]["text"])
                elif e.get("type") == "content_block_start" and e["content_block"].get("type") == "tool_use":
                    yield ("tool", e["content_block"].get("name", ""))
                elif e.get("type") == "message_stop" and got:
                    yield ("text", "\n")
            elif o.get("type") == "result" and o.get("is_error"):
                yield ("error", str(o.get("result", "")))
        proc.wait()
        if proc.returncode not in (0, -9) and not got:
            err = proc.stderr.read().strip()
            self.session = None  # 壊れた会話は捨てる
            yield ("error", err[-300:] or f"claude が終了コード {proc.returncode} で止まった")
        self.last = time.time()
