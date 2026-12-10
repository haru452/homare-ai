import json

import httpx
import pytest

from vtuber.search import SearchError, SearchResult, SerperSearch, load_api_key


def make(handler):
    return SerperSearch(httpx.Client(transport=httpx.MockTransport(handler)), "k")


def organic(n, missing_snippet_at=None):
    items = []
    for i in range(n):
        item = {"title": f"T{i}", "link": f"https://a/{i}", "snippet": f"S{i}"}
        if i == missing_snippet_at:
            del item["snippet"]
        items.append(item)
    return {"organic": items}


def test_search_sends_key_and_japanese_params():
    reqs = []

    def handler(r):
        reqs.append(r)
        return httpx.Response(200, json=organic(1))

    results = make(handler).search("Unity 物理", japanese=True)
    assert str(reqs[0].url) == "https://google.serper.dev/search"
    assert reqs[0].headers["X-API-KEY"] == "k"
    assert json.loads(reqs[0].content) == {"q": "Unity 物理", "num": 5, "gl": "jp", "hl": "ja"}
    assert results[0] == SearchResult("T0", "https://a/0", "S0")


def test_search_without_language_for_errors():
    bodies = []

    def handler(r):
        bodies.append(json.loads(r.content))
        return httpx.Response(200, json=organic(1))

    make(handler).search("error CS0103", japanese=False)
    assert "gl" not in bodies[0] and "hl" not in bodies[0]


def test_search_limits_to_five_and_tolerates_missing_snippet():
    results = make(lambda r: httpx.Response(200, json=organic(7, missing_snippet_at=1))).search("x", japanese=True)
    assert len(results) == 5
    assert results[1].snippet == ""


def test_search_with_no_organic_returns_empty():
    assert make(lambda r: httpx.Response(200, json={})).search("x", japanese=True) == []


def test_search_raises_search_error_on_403():
    with pytest.raises(SearchError):
        make(lambda r: httpx.Response(403, json={"message": "bad key"})).search("x", japanese=True)


def test_search_raises_search_error_on_non_json():
    with pytest.raises(SearchError):
        make(lambda r: httpx.Response(200, text="<html>")).search("x", japanese=True)


def test_load_api_key():
    assert load_api_key({"SERPER_API_KEY": "abc"}) == "abc"
    assert load_api_key({"SERPER_API_KEY": "  "}) is None
    assert load_api_key({}) is None


def test_search_raises_search_error_on_non_object_json():
    with pytest.raises(SearchError):
        make(lambda r: httpx.Response(200, json=[])).search("x", japanese=True)


def test_search_skips_malformed_entries():
    data = {"organic": ["junk", {"title": "T", "link": "https://a", "snippet": "S"}]}
    assert make(lambda r: httpx.Response(200, json=data)).search("x", japanese=True) == [
        SearchResult("T", "https://a", "S")
    ]
