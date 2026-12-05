"""設定。環境変数で上書きできる。"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("ASSISTANT_DATA", ROOT / "data"))

# 頭（claude -p のモデル）: haiku は速い、sonnet は賢いが少し遅い
MODEL = os.environ.get("ASSISTANT_MODEL", "haiku")
# 「詳しく調べて」のときだけ使う、賢いほうのモデル
RESEARCH_MODEL = os.environ.get("ASSISTANT_RESEARCH_MODEL", "sonnet")
RESEARCH_DIR = DATA / "research"  # 詳しい調べもののまとめの置き場

# 読んだり変えたりしてよいフォルダ（これより外のファイルは変えない）
WORKSPACE = Path(os.environ.get("ASSISTANT_WORKSPACE", Path.home() / "ranzo_project")).expanduser()

# 耳: mac = MacBook のマイク（ヘッドホンの音質が落ちない）/ headphones = ヘッドホンのマイク / それ以外は機器名の一部
MIC = os.environ.get("ASSISTANT_MIC", "mac")
WHISPER = os.environ.get("ASSISTANT_WHISPER", "mlx-community/whisper-large-v3-turbo")

# 声: qwen = Qwen3-TTS（既定）/ sbv2 = Style-Bert-VITS2
TTS = os.environ.get("ASSISTANT_TTS", "qwen")
# 用意された声の名前（serena など）。空にすると QWEN_REF の声をまねる
QWEN_VOICE = os.environ.get("ASSISTANT_QWEN_VOICE", "serena")
QWEN_MODEL = os.environ.get("ASSISTANT_QWEN_MODEL", "")  # 空なら声の種類に合うモデル
QWEN_REF = Path(os.environ.get("ASSISTANT_QWEN_REF", ROOT / "assets" / "voice_ref.wav"))
QWEN_REF_TEXT = os.environ.get("ASSISTANT_QWEN_REF_TEXT", "うん、わかった。明日は晴れだよ。")

# sbv2 のときの Hugging Face モデル
VOICE_REPO = os.environ.get("ASSISTANT_VOICE_REPO", "litagin/style_bert_vits2_jvnv")
VOICE_DIR = os.environ.get("ASSISTANT_VOICE_DIR", "jvnv-F1-jp")
VOICE_FILE = os.environ.get("ASSISTANT_VOICE_FILE", "jvnv-F1-jp_e160_s14000.safetensors")
VOICE_STYLE = os.environ.get("ASSISTANT_STYLE", "Neutral")
VOICE_STYLE_WEIGHT = float(os.environ.get("ASSISTANT_STYLE_WEIGHT", "1.0"))
# 大きいほど速い。qwen はそのままの速さが自然、sbv2 は 1.25 が聞きやすい
VOICE_SPEED = float(os.environ.get("ASSISTANT_SPEED", "1.0" if TTS == "qwen" else "1.25"))
BERT = "ku-nlp/deberta-v2-large-japanese-char-wwm"

# 黒板（会話の地図）の画面と、それを書く書記のモデル
SCREEN_PORT = int(os.environ.get("ASSISTANT_SCREEN_PORT", "8765"))
SCRIBE_MODEL = os.environ.get("ASSISTANT_SCRIBE_MODEL", "haiku")

FOLLOW_SEC = float(os.environ.get("ASSISTANT_FOLLOW", "10"))  # 返事のあと、呼びかけなしで続けて話せる秒数
SESSION_IDLE_SEC = 30 * 60  # これだけ空いたら会話をリセット
