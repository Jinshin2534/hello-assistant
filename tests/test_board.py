from assistant.board import Board, board_context, merge_map, merge_minutes, resources_from_tool


def test_merge_keeps_pinned_and_drops_bad_items():
    old = [{"id": "p", "label": "大事", "kind": "idea", "by": "user", "parent": None, "pinned": True}]
    nodes, edges = merge_map(old, {
        "nodes": [
            {"id": "a", "label": "旅行に行く？", "kind": "question", "by": "user"},
            {"id": "b", "label": "予算", "kind": "へんな種類", "by": "?", "parent": "a", "lines": [1, 99, "x"]},
            {"id": "a", "label": "重複", "kind": "idea", "by": "ai"},
            {"id": "", "label": "idなし", "kind": "idea", "by": "ai"},
        ],
        "edges": [{"a": "a", "b": "b", "label": "前提"}, {"a": "a", "b": "zzz", "label": "x"}, {"a": "a", "b": "a"}],
    }, line_ids=[1, 2])
    assert [n["id"] for n in nodes] == ["a", "b", "p"]
    assert nodes[1]["kind"] == "idea" and nodes[1]["by"] == "ai" and nodes[1]["parent"] == "a"
    assert nodes[1]["lines"] == [1]  # ない発言番号は捨てる
    assert nodes[2]["pinned"] and not nodes[2]["new"]
    assert nodes[0]["new"]
    assert edges == [{"a": "a", "b": "b", "label": "前提"}]


def test_merge_keeps_author_and_breaks_parent_loops():
    old = [{"id": "x", "label": "案", "kind": "idea", "by": "ai", "parent": None}]
    nodes, _ = merge_map(old, {"nodes": [
        {"id": "x", "label": "案", "kind": "idea", "by": "user", "parent": "y"},  # 同意しても AI の案のまま
        {"id": "y", "label": "問い", "kind": "question", "by": "user", "parent": "x"},
        {"id": "z", "label": "迷子", "kind": "fact", "by": "doc", "parent": "nothing"},
    ]})
    by_id = {n["id"]: n for n in nodes}
    assert by_id["x"]["by"] == "ai" and not by_id["x"]["new"]
    assert by_id["x"]["parent"] is None or by_id["y"]["parent"] is None  # 輪は切れている
    assert by_id["z"]["parent"] is None and by_id["z"]["by"] == "doc"


def test_minutes_accumulate():
    old = [{"what": "京都に行く"}]
    out = merge_minutes(old, [{"what": "宿を探す", "who": "ユーザー", "due": ""}, {"nope": 1}], "what")
    assert [x["what"] for x in out] == ["京都に行く", "宿を探す"]
    assert merge_minutes(out, None, "what") == out


def test_resources_from_search_and_fetch():
    out = 'Web search results for query: "x"\n\nLinks: [{"title":"天気","url":"https://a.jp/1"},{"title":"","url":"https://b.jp"}]\n\n本文'
    r = resources_from_tool("WebSearch", out)
    assert [x["url"] for x in r] == ["https://a.jp/1", "https://b.jp"]
    assert r[1]["title"] == "https://b.jp"
    assert resources_from_tool("WebFetch", {"url": "https://c.jp"})[0]["url"] == "https://c.jp"
    assert resources_from_tool("WebSearch", {"query": "入力のほう"}) == []
    assert resources_from_tool("Read", "x") == []


def test_context_mentions_fresh_pointing_only():
    st = {"goal": "京都に行く？", "answer": "行ける", "nodes": [{"id": "a", "label": "予算", "kind": "risk", "by": "user"}],
          "todos": [{"what": "宿を探す", "who": "ユーザー", "due": "金曜"}],
          "resources": [], "focus": {"type": "資料", "label": "天気の記事", "at": 100.0}}
    c = board_context(st, now=105)
    assert "いまの問い: 京都に行く？" in c and "予算（不確か）" in c and "宿を探す（ユーザー）（金曜）" in c
    assert "天気の記事" in c and "天気の記事" not in board_context(st, now=200)


def test_board_flow():
    b = Board()
    b.say("user", "京都行こうかな")
    b.add_resources([{"title": "a", "url": "https://a", "via": "検索"}] * 2)
    b.apply_map({"goal": "京都に行く？", "nodes": [{"id": "n", "label": "L", "kind": "fact", "by": "ai", "lines": [1]}],
                 "edges": [], "decisions": [{"what": "行く"}], "parked": [{"what": "行く", "why": ""}, {"what": "宿", "why": "未定"}]})
    b.toggle_pin("n")
    st, _ = b.snapshot()
    assert len(st["resources"]) == 1 and st["nodes"][0]["pinned"] and st["nodes"][0]["lines"] == [1]
    assert st["goal"] == "京都に行く？" and [p["what"] for p in st["parked"]] == ["宿"]
    b.apply_map({"goal": "", "nodes": []})  # 空の答えで前の問いを消さない
    assert b.snapshot()[0]["goal"] == "京都に行く？"
    b.point("項目", "L")
    assert "いまカーソルで指している" in b.context()
    b.clear()
    assert b.snapshot()[0]["goal"] == "" and b.snapshot()[0]["decisions"] == []
