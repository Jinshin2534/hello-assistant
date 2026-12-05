"""本体: 「ハロー、アシスタント」で呼んで、声で話す。"""
import argparse
import os
import warnings
import queue
import sys
import threading
import time

import numpy as np
import sounddevice as sd

warnings.filterwarnings("ignore")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")

from . import config
from datetime import datetime

from .lib import (
    clean_for_speech, extract_confirm, extract_memos, extract_report, find_wake, is_bye, is_no, is_noise,
    is_research, is_stop, is_yes, report_name, speakable, split_sentences,
)

DIM, CYAN, PINK, RESET = "\033[2m", "\033[36m", "\033[35m", "\033[0m"


def log(s):
    print(s, flush=True)


class Assistant:
    def __init__(self, text_mode=False):
        from .board import Board
        from .brain import Brain
        from .scribe import Scribe
        from .screen import serve
        from .voice import Player, Voice, chime

        # 黒板: 会話の地図を画面に映し、書記が裏で書き直す
        config.DATA.mkdir(parents=True, exist_ok=True)
        self.board = Board(config.DATA / "board.json")
        self.scribe = Scribe(self.board, log=lambda s: log(f"{DIM}{s}{RESET}"))
        try:
            serve(self.board, config.SCREEN_PORT)
            self.screen_url = f"http://127.0.0.1:{config.SCREEN_PORT}/"
            log(f"{DIM}黒板: {self.screen_url}{RESET}")
        except OSError as e:
            self.screen_url = None
            log(f"{DIM}(黒板の画面を開けなかった: {e}){RESET}")

        log(f"{DIM}声を読み込み中…{RESET}")
        self.player = Player(Voice(), on_line=lambda t: log(f"{PINK}アシスタント ▸ {t}{RESET}"))
        self.chime = chime()
        self.brain = Brain(config.DATA / "memory.md", board=self.board)
        self.events: queue.Queue = queue.Queue()
        self.text_mode = text_mode
        self.active_until = 0.0
        self.task = None  # いま考えている返事
        self.pending = None  # 「いい？」と聞いている変更 (内容, 聞いた時刻)
        # よく使う声は先に作っておく
        self.player.precache(["ちょっと調べるね。", "うん、なに？", "またね。", "ごめん、うまく考えられなかった。",
                              "わかった、じっくり調べるね。少し待ってて。", "くわしくはレポートに書いといたよ。",
                              "わかった、やめとくね。", "了解、やるね。"])
        if not text_mode:
            from .ears import Ears, Transcriber

            log(f"{DIM}耳を読み込み中…{RESET}")
            self.stt = Transcriber()
            self.ears = Ears(self.events)
            out_name = sd.query_devices(sd.default.device[1])["name"]
            # スピーカーで鳴らすと自分の声を聞いてしまうので、しゃべっている間は耳をふさぐ
            self.speaker_out = any(k in out_name.lower() for k in ["スピーカー", "speaker"])
            log(f"{DIM}マイク: {self.ears.device_name} / 出力: {out_name}{RESET}")

    # 返事をしているあいだ・返事のあと少しは、呼びかけなしで続けて話せる
    def in_conversation(self):
        if self.player.busy() or (self.task and self.task.is_alive()):
            return True
        if self.active_until <= 0:
            return False
        return time.time() < max(self.active_until, self.player.finished_at + config.FOLLOW_SEC)

    def interrupt(self):
        self.player.stop()
        self.brain.cancel()

    def respond(self, text, mode="chat"):
        self.interrupt()
        if self.task:
            self.task.join(timeout=2)
        self.task = threading.Thread(target=self._respond, args=(text, mode), daemon=True)
        self.task.start()

    def _respond(self, text, mode="chat"):
        from .board import resources_from_tool

        gen = self.player.gen
        self.board.say("user", text)
        self.board.set(status="考え中")
        full, spoke, failed = "", False, False
        done = 0  # 読み上げに回した長さ（【メモ】などより前の部分の）
        if mode == "research":
            self.player.say("わかった、じっくり調べるね。少し待ってて。", cache=True)
            spoke = True
        elif mode == "change":
            self.player.say("了解、やるね。", cache=True)
            spoke = True
        for kind, val in self.brain.ask(text, mode):
            if self.player.gen != gen:
                if full.strip():  # 途中で止められても、言いかけたことは発言録に残す
                    self.board.say("ai", clean_for_speech(speakable(full)).strip() + "（中断）")
                self.board.set(status="")
                self.scribe.nudge()
                return  # 止められた
            if kind == "used":
                self.board.add_resources(resources_from_tool(*val))
                continue
            if kind == "tool":
                log(f"{DIM}  ({val}){RESET}")
                if not spoke:
                    self.player.say("ちょっと調べるね。", cache=True)
                    spoke = True
            elif kind == "text":
                full += val
                head = speakable(full)
                sents, rest = split_sentences(head[done:])
                done = len(head) - len(rest)
                for s in sents:
                    s = clean_for_speech(s)
                    if s:
                        self.player.say(s)
                        spoke = True
            elif kind == "error":
                log(f"{DIM}(エラー: {val}){RESET}")
                if not failed:  # 1回の返事で謝るのは1度だけ
                    self.player.say("ごめん、うまく考えられなかった。", cache=True)
                    failed = True
        rest = clean_for_speech(speakable(full)[done:])
        if rest and self.player.gen == gen:
            self.player.say(rest)
        said = clean_for_speech(speakable(full)).strip()
        if said:
            self.board.say("ai", said)
        self.board.set(status="")
        self.scribe.nudge()
        report = extract_report(full)
        if report:
            config.RESEARCH_DIR.mkdir(parents=True, exist_ok=True)
            path = config.RESEARCH_DIR / report_name(text, datetime.now())
            path.write_text(f"# {text}\n\n{report}\n")
            log(f"{CYAN}(レポート: {path}){RESET}")
            self.player.say("くわしくはレポートに書いといたよ。", cache=True)
        plan = extract_confirm(full) if mode == "chat" else None
        self.pending = (plan, time.time()) if plan else None
        if plan:
            log(f"{CYAN}(変更の確認待ち: {plan}){RESET}")
        _, memos = extract_memos(full)
        if memos:
            self.brain.remember(memos)
            log(f"{DIM}(覚えた: {' / '.join(memos)}){RESET}")
        # 「いい？」と聞いたときは、答えを長めに待つ
        self.active_until = time.time() + config.FOLLOW_SEC + (20 if plan else 0)

    def hear(self, text, from_mic=True):
        """聞き取った一文を処理する。"""
        if is_noise(text):
            return
        woke, rest = find_wake(text)
        talking = self.in_conversation()
        if not woke and not talking:
            log(f"{DIM}  …{text}{RESET}")
            return
        log(f"{CYAN}あなた ▸ {text}{RESET}")
        said = rest if woke else text
        # 「いい？」と聞いた変更への返事（2分以内）
        pending = self.pending
        if said:
            self.pending = None  # 答えたら（何と答えても）確認は終わり
        if pending and said and time.time() - pending[1] < 120:
            plan = pending[0]
            if is_yes(said):
                self.respond(f"いいよ。さっきの変更をやって: {plan}", mode="change")
                return
            if is_no(said):
                self.interrupt()
                self.player.say("わかった、やめとくね。", cache=True)
                self.active_until = time.time() + config.FOLLOW_SEC
                return
        if is_stop(said):
            self.interrupt()
            self.active_until = time.time() + config.FOLLOW_SEC
            return
        if woke and not said:
            self.interrupt()
            self.player.play_raw(*self.chime)
            self.player.say("うん、なに？", cache=True)
            self.active_until = time.time() + config.FOLLOW_SEC + 3
            return
        if is_bye(said):
            self.interrupt()
            self.player.say("またね。", cache=True)
            self.active_until = 0
            return
        self.respond(said, mode="research" if is_research(said) else "chat")
        if woke:
            self.player.play_raw(*self.chime)

    def run_mic(self):
        self.ears.start()
        log(f"\n「ハロー、アシスタント」と呼んでね（Ctrl+C で終了）\n")
        while True:
            ev = self.events.get()
            if ev[0] == "start":
                # 話しかけたら、しゃべっている途中でも止まる（ヘッドホンのときだけ）
                if self.player.playing and not self.speaker_out:
                    self.player.stop()
                continue
            audio = ev[1]
            t0 = time.time()
            text = self.stt.transcribe(audio)
            if text:
                log(f"{DIM}  [{len(audio)/16000:.1f}秒 → {time.time()-t0:.1f}秒で文字に]{RESET}")
                self.hear(text)

    def watch_speaker(self):
        """スピーカー出力のとき、しゃべっている間はマイクを止める。"""
        while True:
            self.ears.muted = self.speaker_out and self.player.busy()
            time.sleep(0.05)

    def run_text(self):
        log("文字で話しかけてね（「ハロー、アシスタント」で呼ぶ。Ctrl+D で終了）")
        for line in sys.stdin:
            self.hear(line.strip(), from_mic=False)
            time.sleep(0.3)
            while (self.task and self.task.is_alive()) or self.player.busy():
                time.sleep(0.1)


def main():
    ap = argparse.ArgumentParser(description="ハローアシスタント: 声で話す自分専用 AI")
    ap.add_argument("--text", action="store_true", help="マイクの代わりに文字で話しかける（試し用）")
    ap.add_argument("--screen", action="store_true", help="黒板（会話の地図）をブラウザで開く")
    ap.add_argument("--ready-chime", action="store_true", help="聞き始めたら「ポン」と鳴らす（自動起動用）")
    a = ap.parse_args()
    m = Assistant(text_mode=a.text)
    if a.screen and m.screen_url:
        import subprocess
        subprocess.run(["open", m.screen_url])
    try:
        if a.text:
            m.run_text()
        else:
            threading.Thread(target=m.watch_speaker, daemon=True).start()
            if a.ready_chime:
                m.player.play_raw(*m.chime)
            m.run_mic()
    except KeyboardInterrupt:
        log("\nまたね。")


if __name__ == "__main__":
    main()
