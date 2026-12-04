from assistant.lib import find_wake, split_sentences, extract_memos, clean_for_speech, is_noise, is_stop, is_bye


def test_wake_variants():
    for t, rest in [
        ("ハローアシスタント、明日の天気は？", "明日の天気は？"),
        ("ハロー、アシスタント。今何時？", "今何時？"),
        ("はろーあしすたんと", ""),
        ("ハロアシスタント タイマー3分", "タイマー3分"),
        ("Hello Assistant, what's up", "what's up"),
        ("Hello, assistant.", ""),
        ("ねえ、ハローアシスタント、調べて", "調べて"),
    ]:
        ok, r = find_wake(t)
        assert ok, t
        assert r == rest, (t, r)


def test_wake_not_in_middle():
    assert not find_wake("アシスタントってどういう仕事？")[0]  # ハローがない
    assert not find_wake("きのう会社でハローアシスタントの話をした")[0]  # 文の途中
    assert not find_wake("今日はいい天気ですね")[0]
    assert not find_wake("ハローワークに行った")[0]


def test_split_sentences_streaming():
    s, rest = split_sentences("こんにちは。今日は晴れ")
    assert s == ["こんにちは。"] and rest == "今日は晴れ"
    s, rest = split_sentences("ほんと！？すごい\nうん")
    assert s == ["ほんと！？", "すごい"] and rest == "うん"


def test_memo():
    t, m = extract_memos("了解、覚えたよ。【メモ: 誕生日は5月3日】")
    assert m == ["誕生日は5月3日"] and "メモ" not in t


def test_clean():
    assert clean_for_speech("**大事**なのは `x` です 🎉 https://a.b/c") == "大事なのは x です"
    assert clean_for_speech("- いち\n- に") == "いち\nに"


def test_noise_and_commands():
    assert is_noise("ご視聴ありがとうございました")
    assert is_noise("あ")
    assert not is_noise("明日の予定を教えて")
    assert is_stop("ストップ") and is_stop("止めて！")
    assert not is_stop("止めてあった自転車はどこ？")
    assert is_bye("おやすみ") and is_bye("またね")


from datetime import datetime

from assistant.lib import extract_confirm, extract_report, is_no, is_research, is_yes, report_name, speakable


def test_research_intent():
    assert is_research("Mac の音声合成について詳しく調べて")
    assert is_research("最近の電気自動車、リサーチしといて")
    assert is_research("京都の紅葉スポット調べてまとめて")
    assert not is_research("明日の天気調べて")


def test_confirm_and_report_markers():
    t = "README に使い方を足すね、いい？【確認: hello-assistant/README.md の末尾に「使い方」節を追加】"
    assert extract_confirm(t) == "hello-assistant/README.md の末尾に「使い方」節を追加"
    assert speakable(t) == "README に使い方を足すね、いい？"
    assert extract_confirm("ふつうの返事。") is None
    r = "要点はこう。\n【メモ: 車が好き】\n【レポート】\n# まとめ\n- A\n"
    assert extract_report(r) == "# まとめ\n- A"
    assert speakable(r) == "要点はこう。\n"
    assert extract_report("レポートなし") is None


def test_yes_no():
    for y in ["うん", "いいよ", "お願い", "うん、やって", "OK", "オッケー"]:
        assert is_yes(y), y
    for n in ["だめ", "いや、やめとこ", "ちょっと待って", "ううん", "違う"]:
        assert is_no(n) and not is_yes(n), n
    assert not is_yes("うんと長い別の話なんだけど明日の予定どうなってる")


def test_report_name():
    assert report_name("Mac の音声合成について詳しく調べて", datetime(2026, 12, 4, 9, 5)) == "2026-12-04-0905-Mac-の音声合成について詳しく調べて.md"


from assistant.watch import is_connected, settled


def test_watch_helpers():
    assert is_connected(["WH-1000XM6"]) and is_connected(["wh-1000xm6 (2)"])
    assert not is_connected(["JBL Flip 6"]) and not is_connected([])
    assert settled([True]) is None
    assert settled([False, True]) is None
    assert settled([True, True]) is True
    assert settled([True, False, False]) is False
