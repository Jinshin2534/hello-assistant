"""耳: マイクを聞き続け、声のかたまり（発話）ごとに切り出して文字にする。"""
import collections
import queue
import threading

import numpy as np
import sounddevice as sd

from . import config

SR = 16000
CHUNK = 512  # silero-vad は 16kHz で 512 サンプルずつ
CHUNK_SEC = CHUNK / SR


def pick_mic(want: str):
    devs = sd.query_devices()
    ins = [(i, d["name"]) for i, d in enumerate(devs) if d["max_input_channels"] > 0]
    want_l = want.lower()
    if want_l == "mac":
        keys = ["macbook", "mac mini", "imac", "内蔵", "built-in"]
    elif want_l == "headphones":
        keys = ["wh-", "wf-", "airpods", "headphone", "ヘッドホン"]
    else:
        keys = [want_l]
    for i, name in ins:
        if any(k in name.lower() for k in keys):
            return i, name
    i = sd.default.device[0]
    return i, devs[i]["name"]


class Ears:
    """events に ("start",) と ("segment", 音声) を流す。"""

    def __init__(self, events: queue.Queue):
        from silero_vad import load_silero_vad
        import torch

        self.torch = torch
        self.vad = load_silero_vad()
        self.events = events
        self.raw: queue.Queue = queue.Queue()
        self.device, self.device_name = pick_mic(config.MIC)
        self.muted = False  # スピーカーで鳴らしている間は自分の声を聞かないように

    def start(self):
        self.stream = sd.InputStream(
            device=self.device, samplerate=SR, channels=1, dtype="float32",
            blocksize=CHUNK, callback=lambda d, *_: self.raw.put(d[:, 0].copy()),
        )
        self.stream.start()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        pre = collections.deque(maxlen=int(0.35 / CHUNK_SEC))
        buf, speaking, silence, voiced = [], False, 0, 0
        end_silence = int(0.7 / CHUNK_SEC)
        start_after = int(0.25 / CHUNK_SEC)
        max_len = int(20 / CHUNK_SEC)
        while True:
            x = self.raw.get()
            if len(x) != CHUNK:
                continue
            if self.muted:
                pre.clear(); buf, speaking, silence, voiced = [], False, 0, 0
                self.vad.reset_states()
                continue
            p = self.vad(self.torch.from_numpy(np.ascontiguousarray(x, np.float32)), SR).item()
            if not speaking:
                pre.append(x)
                if p > 0.5:
                    speaking, buf, silence, voiced = True, list(pre), 0, 1
                continue
            buf.append(x)
            if p > 0.35:
                silence = 0
                voiced += 1
                if voiced == start_after:
                    self.events.put(("start",))
            else:
                silence += 1
            if silence >= end_silence or len(buf) >= max_len:
                if voiced >= start_after:
                    self.events.put(("segment", np.concatenate(buf)))
                speaking, buf = False, []
                pre.clear()
                self.vad.reset_states()


class Transcriber:
    def __init__(self):
        import mlx_whisper

        self.mw = mlx_whisper
        self.transcribe(np.zeros(SR, np.float32))  # 最初の読み込みをここで済ませる

    def transcribe(self, audio: np.ndarray) -> str:
        r = self.mw.transcribe(
            audio, path_or_hf_repo=config.WHISPER, language="ja",
            initial_prompt="ハロー、アシスタント。AIアシスタントとの会話。", condition_on_previous_text=False,
            no_speech_threshold=0.6,
        )
        return r["text"].strip()
