import time

from assistant.board import Board, board_context, merge_map, resources_from_tool


def test_merge_keeps_pinned_and_drops_bad_items():
    old = [{"id": "p", "label": "大事", "kind": "idea", "by": "user", "pinned": True}]
    s, nodes, edges = merge_map(old, {
        "summary": "要約", "nodes": [
            {"id": "a", "label": "旅行", "kind": "topic", "by": "user"},
            {"id": "b", "label": "予算", "kind": "へんな種類", "by": "?"},
            {"id": "a", "label": "重複", "kind": "topic", "by": "ai"},
            {"id": "", "label": "idなし", "kind": "topic", "by": "ai"},
        ],
        "edges": [{"a": "a", "b": "b", "label": "前提"}, {"a": "a", "b": "zzz", "label": "x"}, {"a": "a", "b": "a"}],
    })
    assert s == "要約"
    assert [n["id"] for n in nodes] == ["a", "b", "p"]
    assert nodes[1]["kind"] == "topic" and nodes[1]["by"] == "ai"
    assert nodes[2]["pinned"]
    assert edges == [{"a": "a", "b": "b", "label": "前提"}]


def test_resources_from_search_and_fetch():
    out = 'Web search results for query: "x"\n\nLinks: [{"title":"天気","url":"https://a.jp/1"},{"title":"","url":"https://b.jp"}]\n\n本文'
    r = resources_from_tool("WebSearch", out)
    assert [x["url"] for x in r] == ["https://a.jp/1", "https://b.jp"]
    assert r[1]["title"] == "https://b.jp"
    assert resources_from_tool("WebFetch", {"url": "https://c.jp"})[0]["url"] == "https://c.jp"
    assert resources_from_tool("WebSearch", {"query": "入力のほう"}) == []
    assert resources_from_tool("Read", "x") == []


def test_context_mentions_fresh_pointing_only():
    st = {"summary": "旅行の相談", "nodes": [{"id": "a", "label": "予算", "kind": "uncertain", "by": "user"}],
          "resources": [], "focus": {"type": "資料", "label": "天気の記事", "at": 100.0}}
    c = board_context(st, now=105)
    assert "旅行の相談" in c and "予算（不確か）" in c and "天気の記事" in c
    assert "天気の記事" not in board_context(st, now=200)


def test_board_resources_dedupe_and_pin():
    b = Board()
    b.add_resources([{"title": "a", "url": "https://a", "via": "検索"}] * 2)
    b.apply_map({"summary": "s", "nodes": [{"id": "n", "label": "L", "kind": "fact", "by": "ai"}], "edges": []})
    b.toggle_pin("n")
    st, v = b.snapshot()
    assert len(st["resources"]) == 1 and st["nodes"][0]["pinned"] and v == 3
    b.point("項目", "L")
    assert "いまカーソルで指している" in b.context()
