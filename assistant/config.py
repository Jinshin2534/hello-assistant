"""設定。環境変数で上書きできる。"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("ASSISTANT_DATA", ROOT / "data"))

# 頭（claude -p のモデル）: haiku は速い、sonnet は賢いが少し遅い
MODEL = os.environ.get("ASSISTANT_MODEL", "haiku")

# 耳: mac = MacBook のマイク（ヘッドホンの音質が落ちない）/ headphones = ヘッドホンのマイク / それ以外は機器名の一部
MIC = os.environ.get("ASSISTANT_MIC", "mac")
WHISPER = os.environ.get("ASSISTANT_WHISPER", "mlx-community/whisper-large-v3-turbo")

# 声: Hugging Face の Style-Bert-VITS2 モデル
VOICE_REPO = os.environ.get("ASSISTANT_VOICE_REPO", "litagin/style_bert_vits2_jvnv")
VOICE_DIR = os.environ.get("ASSISTANT_VOICE_DIR", "jvnv-F1-jp")
VOICE_FILE = os.environ.get("ASSISTANT_VOICE_FILE", "jvnv-F1-jp_e160_s14000.safetensors")
VOICE_STYLE = os.environ.get("ASSISTANT_STYLE", "Neutral")
VOICE_STYLE_WEIGHT = float(os.environ.get("ASSISTANT_STYLE_WEIGHT", "1.0"))
VOICE_SPEED = float(os.environ.get("ASSISTANT_SPEED", "1.25"))  # 大きいほど速い
BERT = "ku-nlp/deberta-v2-large-japanese-char-wwm"

FOLLOW_SEC = float(os.environ.get("ASSISTANT_FOLLOW", "10"))  # 返事のあと、呼びかけなしで続けて話せる秒数
SESSION_IDLE_SEC = 30 * 60  # これだけ空いたら会話をリセット
