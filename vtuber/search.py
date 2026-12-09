"""Serper（Googleの検索結果を返すAPI）でWeb検索する。"""

from collections.abc import Mapping
from dataclasses import dataclass

import httpx

SERPER_URL = "https://google.serper.dev/search"
MAX_RESULTS = 5


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str


class SearchError(Exception):
    pass


def load_api_key(environ: Mapping[str, str]) -> str | None:
    key = environ.get("SERPER_API_KEY", "").strip()
    return key or None


class SerperSearch:
    def __init__(self, client: httpx.Client, api_key: str):
        self.client = client
        self.api_key = api_key

    def search(self, query: str, japanese: bool) -> list[SearchResult]:
        body: dict = {"q": query, "num": MAX_RESULTS}
        if japanese:
            body.update(gl="jp", hl="ja")
        try:
            r = self.client.post(SERPER_URL, headers={"X-API-KEY": self.api_key}, json=body, timeout=10)
            r.raise_for_status()
            data = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise SearchError(f"検索に失敗しました: {e}") from e
        if not isinstance(data, dict) or not isinstance(data.get("organic", []), list):
            raise SearchError("検索に失敗しました: 予期しない応答の形です")
        items = [i for i in data.get("organic", []) if isinstance(i, dict)]
        return [
            SearchResult(str(i.get("title", "")), str(i.get("link", "")), str(i.get("snippet", "")))
            for i in items[:MAX_RESULTS]
        ]
