from muse.lib import find_wake, split_sentences, extract_memos, clean_for_speech, is_noise, is_stop, is_bye


def test_wake_variants():
    for t, rest in [
        ("ねえミューズ、明日の天気は？", "明日の天気は？"),
        ("ねえ、みゅーず。今何時？", "今何時？"),
        ("ねぇミューズ", ""),
        ("ミューズさん、タイマー3分", "タイマー3分"),
        ("Hey Muse what's up", "what's up"),
        ("ねーミュウズ 調べて", "調べて"),
    ]:
        ok, r = find_wake(t)
        assert ok, t
        assert r == rest, (t, r)


def test_wake_not_in_middle():
    assert not find_wake("きのう美術館でミューズの絵を見た")[0]
    assert not find_wake("今日はいい天気ですね")[0]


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
