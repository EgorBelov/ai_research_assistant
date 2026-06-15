"""Поиск источников через DuckDuckGo."""

from __future__ import annotations

import asyncio
from typing import Any


def _dedup(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for item in items:
        url = (item.get("url") or "").strip()
        title = (item.get("title") or "").strip()
        key = url or title
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def _search_sync(query: str, max_results: int) -> list[dict[str, Any]]:
    """Синхронный вызов DuckDuckGo (запускается в executor'е)."""
    try:
        from ddgs import DDGS  # noqa: WPS433
    except ImportError:
        try:
            from duckduckgo_search import DDGS  # noqa: WPS433, WPS440
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "Не установлен ни ddgs, ни duckduckgo-search. "
                "pip install ddgs"
            ) from exc

    raw: list[dict[str, Any]] = []
    try:
        with DDGS() as ddgs:
            for entry in ddgs.text(query, max_results=max_results, region="wt-wt"):
                raw.append(
                    {
                        "title": entry.get("title") or "",
                        "url": entry.get("href") or entry.get("url") or "",
                        "snippet": entry.get("body") or entry.get("snippet") or "",
                        "query": query,
                    }
                )
    except Exception as exc:  # noqa: BLE001
        # Возвращаем пустой список — верхний уровень решит, что делать
        return [{"_error": str(exc), "query": query, "title": "", "url": "", "snippet": ""}]

    return raw


async def search_web(
    queries: list[str],
    per_query: int = 4,
    target_total: int = 10,
) -> list[dict[str, Any]]:
    """Запустить серию поисковых запросов и вернуть уникальные источники."""
    loop = asyncio.get_running_loop()
    all_results: list[dict[str, Any]] = []

    for query in queries:
        results = await loop.run_in_executor(None, _search_sync, query, per_query)
        # отсеиваем технические записи об ошибках
        ok_results = [r for r in results if not r.get("_error")]
        all_results.extend(ok_results)

    unique = _dedup(all_results)
    return unique[:target_total]
