"""声: 文を音にし、途中で止められるように少しずつ流す。

声は 2 種類から選ぶ（ASSISTANT_TTS）。
- qwen: Qwen3-TTS の用意された声（既定 serena）か、assets/voice_ref.wav の声まね。mlx-audio は
  Python 3.12 が要るので、tts_qwen/ の別環境で動かしてパイプでやりとりする。
- sbv2: Style-Bert-VITS2（この環境の中で動く）。
"""
import json
import os
import queue
import subprocess
import threading
import time

import numpy as np
import sounddevice as sd

from . import config


class SBV2Voice:
    def __init__(self):
        from huggingface_hub import hf_hub_download
        from style_bert_vits2.constants import Languages
        from style_bert_vits2.nlp import bert_models
        from style_bert_vits2.logging import logger
        from style_bert_vits2.tts_model import TTSModel

        logger.remove()  # 読み上げのたびに出るログを消す

        # transformers 5 は保存時の dtype（fp16）で読むので float32 に戻す
        bert_models.load_model(Languages.JP, config.BERT).float()
        bert_models.load_tokenizer(Languages.JP, config.BERT)
        p = lambda f: hf_hub_download(config.VOICE_REPO, f"{config.VOICE_DIR}/{f}")
        self.model = TTSModel(
            model_path=p(config.VOICE_FILE), config_path=p("config.json"),
            style_vec_path=p("style_vectors.npy"), device="cpu",
        )
        self.model.load()

    def synth(self, text: str):
        sr, a = self.model.infer(
            text=text, style=config.VOICE_STYLE, style_weight=config.VOICE_STYLE_WEIGHT,
            length=1.0 / config.VOICE_SPEED,
        )
        a = a.astype(np.float32)
        if np.abs(a).max() > 1.5:
            a /= 32768.0
        return sr, a


class QwenVoice:
    def __init__(self):
        env = dict(
            os.environ,
            ASSISTANT_QWEN_MODEL=config.QWEN_MODEL,
            ASSISTANT_QWEN_VOICE=config.QWEN_VOICE,
            ASSISTANT_QWEN_REF=str(config.QWEN_REF),
            ASSISTANT_QWEN_REF_TEXT=config.QWEN_REF_TEXT,
            ASSISTANT_QWEN_POST_SPEED=str(config.VOICE_SPEED),
        )
        tts = config.ROOT / "tts_qwen"
        self.proc = subprocess.Popen(
            ["uv", "run", "--quiet", "--project", str(tts), "python", "-W", "ignore", str(tts / "worker.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
        )
        self.lock = threading.Lock()  # 1 文ずつ順に
        if b"ready" not in self.proc.stdout.readline():
            raise RuntimeError("声の準備に失敗しました（tts_qwen を uv sync してあるか確かめてください）")

    def synth(self, text: str):
        with self.lock:
            self.proc.stdin.write((json.dumps({"text": text}, ensure_ascii=False) + "\n").encode())
            self.proc.stdin.flush()
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("声のプロセスが止まりました")
            h = json.loads(line)
            if "error" in h:
                raise RuntimeError(h["error"])
            a = np.frombuffer(self.proc.stdout.read(h["n"] * 4), dtype=np.float32).copy()
        return h["sr"], a


def Voice():
    return QwenVoice() if config.TTS == "qwen" else SBV2Voice()


class Player:
    """文をためて、作りながら順に鳴らす。stop() でいつでも止まる。"""

    def __init__(self, voice, on_line=None):
        self.voice = voice
        self.texts: queue.Queue = queue.Queue()
        self.audio: queue.Queue = queue.Queue()
        self.gen = 0  # stop のたびに増やし、古い文を捨てる
        self.playing = False
        self.pending = 0
        self.finished_at = 0.0
        self.on_line = on_line
        self._cache = {}
        threading.Thread(target=self._synth_loop, daemon=True).start()
        threading.Thread(target=self._play_loop, daemon=True).start()

    def busy(self):
        return self.pending > 0 or self.playing

    def precache(self, texts):
        for t in texts:
            self._cache[t] = self.voice.synth(t)

    def say(self, text: str, cache=False):
        self.pending += 1
        self.texts.put((self.gen, text, cache))

    def play_raw(self, sr, a):
        self.pending += 1
        self.audio.put((self.gen, None, sr, a))

    def stop(self):
        self.gen += 1
        for q in (self.texts, self.audio):
            while True:
                try:
                    q.get_nowait()
                    self.pending = max(0, self.pending - 1)
                except queue.Empty:
                    break

    def _synth_loop(self):
        while True:
            g, text, cache = self.texts.get()
            if g != self.gen:
                self.pending = max(0, self.pending - 1)
                continue
            try:
                if cache and text in self._cache:
                    sr, a = self._cache[text]
                else:
                    sr, a = self.voice.synth(text)
                    if cache:
                        self._cache[text] = (sr, a)
            except Exception as e:  # 読めない文は飛ばす
                print(f"  (声にできなかった: {e})")
                self.pending = max(0, self.pending - 1)
                continue
            self.audio.put((g, text, sr, a))

    def _play_loop(self):
        while True:
            g, text, sr, a = self.audio.get()
            if g != self.gen:
                self.pending = max(0, self.pending - 1)
                continue
            self.playing = True
            if text and self.on_line:
                self.on_line(text)
            try:
                with sd.OutputStream(samplerate=sr, channels=1, dtype="float32") as out:
                    step = sr // 20
                    for i in range(0, len(a), step):
                        if g != self.gen:
                            break
                        out.write(a[i:i + step].reshape(-1, 1))
                    if g == self.gen:
                        out.write(np.zeros((sr // 8, 1), np.float32))
            except Exception as e:
                print(f"  (再生エラー: {e})")
            self.playing = False
            self.pending = max(0, self.pending - 1)
            self.finished_at = time.time()


def chime(up=True, sr=44100):
    """呼ばれたときの「ポン」。"""
    t = np.arange(int(sr * 0.09)) / sr
    f = (880, 1320) if up else (1320, 880)
    tone = np.concatenate([np.sin(2 * np.pi * f[0] * t), np.sin(2 * np.pi * f[1] * t)])
    env = np.minimum(1, np.arange(len(tone)) / 300) * np.exp(-np.arange(len(tone)) / (sr * 0.12))
    return sr, (0.25 * tone * env).astype(np.float32)
