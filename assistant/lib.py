"""音や外部に触れない純粋関数（テスト対象）。"""
import re
import unicodedata

# 「ハロー、アシスタント」の聞き取りゆれ（カタカナ・大文字にしてから当てる）
_HELLO = r"(?:ハロー|ハロ|ハローウ|ハーロー|ヘロー|ヘロウ|ハロウ|HELLO|HALLO)"
_ASSIST = r"(?:アシスタント|アシスタンツ|アシスタンス|ASSISTANT)"
_SEP = r"[\s、。,.!?！？ー〜]*"
WAKE = re.compile(_HELLO + _SEP + _ASSIST)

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
    """呼びかけ（ハロー、アシスタント）があれば (True, そのあとの言葉) を返す。

    文の頭近く（前に「ねえ」くらいまで）にあるときだけ呼びかけとみなし、
    「きのうハローアシスタントの話をした」のような話題は呼びかけにしない。
    """
    raw = text.strip()  # 長さを変えないため NFKC はかけない
    kata = to_katakana(raw).upper()
    m = WAKE.search(kata)
    if not m:
        return False, raw
    head = re.sub(r"[\s、。,.!?！？ー]+", "", kata[: m.start()])
    if len(head) > 4:
        return False, raw
    rest = raw[m.end():].lstrip(" 、。,.!?！？ー〜")
    return True, rest.strip()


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


# ---- 詳しい調べもの・ファイルの変更 ----

_RESEARCH = re.compile(r"(詳しく|くわしく|じっくり|徹底的に|がっつり)(調べ|しらべ|リサーチ)|リサーチ|調べてまとめ|しらべてまとめ")


def is_research(text: str) -> bool:
    """「詳しく調べて」のような、時間をかけた調べものの頼み。"""
    return bool(_RESEARCH.search(text))


_CONFIRM = re.compile(r"【確認[:：]\s*(.+?)】", re.S)
_REPORT = re.compile(r"【レポート】(.*?)(?:【/レポート】|$)", re.S)


def extract_confirm(text: str):
    """ファイルを変える前の【確認: 何をどう変えるか】を取り出す。なければ None。"""
    m = _CONFIRM.search(text)
    return m.group(1).strip() if m else None


def extract_report(text: str):
    """【レポート】から後ろ（詳しいまとめ）を取り出す。なければ None。"""
    m = _REPORT.search(text)
    if not m:
        return None
    body = _MEMO.sub("", m.group(1)).strip()
    return body or None


def speakable(text: str) -> str:
    """読み上げる部分: 最初の【（メモ・確認・レポート）より前だけ。"""
    i = text.find("【")
    return text if i < 0 else text[:i]


_YES = ["うん", "いいよ", "いい", "はい", "おねがい", "お願い", "やって", "オッケー", "OK", "おけ", "どうぞ", "大丈夫", "だいじょうぶ", "よろしく", "そうして", "進めて", "すすめて"]
_NO = ["だめ", "ダメ", "いや", "やめ", "まって", "待って", "ちがう", "違う", "いらない", "キャンセル", "やらない", "なし", "ううん"]


def is_no(text: str) -> bool:
    t = normalize(text)
    return len(t) <= 14 and any(normalize(w) in t for w in _NO)


def is_yes(text: str) -> bool:
    t = normalize(text)
    return len(t) <= 14 and not is_no(text) and any(normalize(w) in t for w in _YES)


def report_name(question: str, now) -> str:
    """レポートのファイル名: 日時＋頼んだ言葉の頭。"""
    slug = re.sub(r"[\\/:*?\"<>|\s、。,.!?！？「」]+", "-", question).strip("-")[:24] or "research"
    return f"{now:%Y-%m-%d-%H%M}-{slug}.md"
