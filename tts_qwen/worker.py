"""声の別プロセス: Qwen3-TTS で読む。

ASSISTANT_QWEN_VOICE があれば CustomVoice の用意された声（serena など）、
なければ Base で手本の声（ASSISTANT_QWEN_REF）をまねる。

標準入力に 1 行 1 つの JSON {"text": "..."} を受け、
標準出力に {"sr": 24000, "n": サンプル数} の 1 行と float32 のバイト列を返す。
失敗したら {"error": "..."} の 1 行だけを返す。ログは標準エラーへ。

速さは手本の音声を伸び縮みさせて合わせる（Qwen3 は話す速さを手本から写すので、
できあがりを後から縮めるより声が自然なまま）。
"""
import json
import os
import sys
import warnings

warnings.filterwarnings("ignore")

out = os.fdopen(os.dup(sys.stdout.fileno()), "wb")  # 返事専用
os.dup2(sys.stderr.fileno(), sys.stdout.fileno())  # ライブラリの print は標準エラーへ
sys.stdout = sys.stderr

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402


def stretch(a: np.ndarray, sr: int, speed: float) -> np.ndarray:
    """高さを変えずに速さだけ変える（WSOLA）。"""
    if abs(speed - 1.0) < 1e-3:
        return a
    from audiotsm import wsola
    from audiotsm.io.array import ArrayReader, ArrayWriter

    reader = ArrayReader(a.reshape(1, -1).astype(np.float32))
    writer = ArrayWriter(1)
    wsola(1, speed=speed, frame_length=int(sr * 0.04), synthesis_hop=int(sr * 0.01)).run(reader, writer)
    return writer.data.reshape(-1).astype(np.float32)


def main():
    voice = os.environ.get("ASSISTANT_QWEN_VOICE", "")
    default = "CustomVoice" if voice else "Base"
    repo = os.environ.get("ASSISTANT_QWEN_MODEL") or f"mlx-community/Qwen3-TTS-12Hz-0.6B-{default}-8bit"
    ref_speed = float(os.environ.get("ASSISTANT_QWEN_REF_SPEED", "1.0"))  # 手本を何倍速にするか
    post_speed = float(os.environ.get("ASSISTANT_QWEN_POST_SPEED", "1.0"))  # できあがりを何倍速にするか

    import mlx.core as mx
    from mlx_audio.tts.utils import load_model

    model = load_model(repo)
    sr = model.sample_rate
    if voice:
        how = dict(voice=voice)
    else:
        ref, ref_sr = sf.read(os.environ["ASSISTANT_QWEN_REF"], dtype="float32")
        if ref.ndim > 1:
            ref = ref.mean(axis=1)
        if ref_sr != sr:
            x = np.linspace(0, len(ref) - 1, int(len(ref) * sr / ref_sr))
            ref = np.interp(x, np.arange(len(ref)), ref).astype(np.float32)
        how = dict(ref_audio=mx.array(stretch(ref, sr, ref_speed)), ref_text=os.environ["ASSISTANT_QWEN_REF_TEXT"])

    def synth(text):
        parts = list(model.generate(text=text, lang_code="japanese", **how))
        a = np.concatenate([np.array(p.audio, dtype=np.float32).reshape(-1) for p in parts])
        return stretch(a, sr, post_speed)

    synth("うん。")  # 最初の 1 回は遅いので、ここで済ませる
    out.write(b'{"ready": true}\n')
    out.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            a = synth(json.loads(line)["text"])
            out.write(json.dumps({"sr": sr, "n": len(a)}).encode() + b"\n")
            out.write(a.tobytes())
        except Exception as e:  # 1 文の失敗で止まらない
            out.write(json.dumps({"error": str(e)}, ensure_ascii=False).encode() + b"\n")
        out.flush()


if __name__ == "__main__":
    main()
