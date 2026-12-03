"""音や外部に触れない純粋関数（テスト対象）。"""
import re
import unicodedata

WAKE_NAMES = ["ミューズ", "ミューツ", "ミュウズ", "ミューず", "ミューズー", "ニューズ", "MUSE", "ミューズさん"]

_HALLUCINATIONS = [
    "ご視聴ありがとうございました", "チャンネル登録", "おやすみなさい", "ありがとうございました",
    "字幕", "最後までご視聴", "お疲れ様でした",
]


def to_katakana(s: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).upper()
    s = to_katakana(s)
    return re.sub(r"[\s、。,.!?！？「」『』…・〜~ー\-]+", lambda m: "ー" if set(m.group()) <= {"ー"} else "", s)


def find_wake(text: str):
    """呼びかけ（ねえミューズ）があれば (True, そのあとの言葉) を返す。

    「ミューズ」が文の頭近く（最初の8文字以内）にあるときだけ呼びかけとみなす。
    途中に出てくる「ミューズって何？」のような話題は呼びかけにしない。
    """
    raw = text.strip()  # 長さを変えないため NFKC はかけない
    kata = to_katakana(raw).upper()
    for name in sorted(WAKE_NAMES, key=len, reverse=True):
        n = name.upper()
        for m in re.finditer(re.escape(n), kata):
            head = re.sub(r"[\s、。,.!?！？ー]+", "", kata[: m.start()])
            if len(head) > 4:
                continue
            rest = raw[m.end():]
            rest = re.sub(r"^(さん|ちゃん)", "", rest)
            rest = rest.lstrip(" 、。,.!?！？ー〜")
            return True, rest.strip()
    return False, text.strip()


def is_noise(text: str) -> bool:
    """Whisper が無音や雑音から作りがちな文、短すぎる文を弾く。"""
    t = normalize(text)
    if len(t) < 2:
        return True
    return any(normalize(h) in t for h in _HALLUCINATIONS) and len(t) < 30


_SENT_END = re.compile(r"(.+?[。！？!?\n]+|.{60,}?[、,])")


def split_sentences(buf: str):
    """流れてくる文字から、読み上げられる区切り（文）を取り出す。(文のリスト, 残り)"""
    out = []
    pos = 0
    for m in _SENT_END.finditer(buf):
        if m.start() != pos:
            break
        s = m.group().strip()
        if s:
            out.append(s)
        pos = m.end()
    return out, buf[pos:]


_MEMO = re.compile(r"[【\[]メモ[:：]\s*(.+?)[】\]]")


def extract_memos(text: str):
    memos = [m.strip() for m in _MEMO.findall(text)]
    return _MEMO.sub("", text), memos


def clean_for_speech(text: str) -> str:
    """読み上げ用に、マークダウンやURL・絵文字を外す。"""
    t, _ = extract_memos(text)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"```.*?```", "", t, flags=re.S)
    t = re.sub(r"[`*_#>|]+", "", t)
    t = re.sub(r"^\s*[-・•]\s*", "", t, flags=re.M)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = "".join(c for c in t if unicodedata.category(c) != "So")
    t = re.sub(r"[ \t]+", " ", t)
    return t.strip()


_STOP_WORDS = ["ストップ", "とめて", "止めて", "やめて", "もういい", "だまって", "黙って", "しずかに", "静かに"]
_BYE_WORDS = ["おやすみ", "ありがとうもういい", "ばいばい", "バイバイ", "またね", "以上"]


def is_stop(text: str) -> bool:
    t = normalize(text)
    return len(t) <= 8 and any(normalize(w) in t for w in _STOP_WORDS)


def is_bye(text: str) -> bool:
    t = normalize(text)
    return len(t) <= 12 and any(normalize(w) in t for w in _BYE_WORDS)
