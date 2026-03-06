"""NewsAPI collector — fetches last-24h articles for each tracked company."""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

logger = logging.getLogger(__name__)

NEWS_API_BASE = "https://newsapi.org/v2/everything"


class NewsCollector:
    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("NEWS_API_KEY")
        if not self.api_key:
            raise ValueError("NEWS_API_KEY not set")
        self.session = requests.Session()
        self.session.headers.update({"X-Api-Key": self.api_key})

    def collect(self, companies: list[dict]) -> list[dict]:
        """Return a flat list of article dicts across all companies."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        articles: list[dict] = []
        for company in companies:
            for term in company.get("search_terms", [company["name"]]):
                try:
                    items = self._fetch(term, cutoff)
                    for item in items:
                        item["company"] = company["name"]
                        item["ticker"] = company["ticker"]
                        item["segment"] = company["segment"]
                        item["source_type"] = "news"
                    articles.extend(items)
                except Exception as exc:
                    logger.warning("NewsAPI error for %s / %r: %s", company["name"], term, exc)
        return _deduplicate(articles)

    def _fetch(self, query: str, cutoff: datetime) -> list[dict]:
        from_ts = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")
        params = {
            "q": query,
            "from": from_ts,
            "sortBy": "publishedAt",
            "language": "en",
            "pageSize": 20,
        }
        resp = self.session.get(NEWS_API_BASE, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        results = []
        for article in data.get("articles", []):
            results.append({
                "headline": article.get("title", ""),
                "summary": article.get("description") or article.get("content", ""),
                "url": article.get("url", ""),
                "published_at": article.get("publishedAt", ""),
                "source": article.get("source", {}).get("name", ""),
            })
        return results


def _deduplicate(articles: list[dict]) -> list[dict]:
    seen_urls: set[str] = set()
    unique = []
    for a in articles:
        url = a.get("url", "")
        if url and url not in seen_urls:
            seen_urls.add(url)
            unique.append(a)
    return unique
