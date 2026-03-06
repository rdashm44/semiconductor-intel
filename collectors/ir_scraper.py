"""IR page scraper — BeautifulSoup-based press release extractor."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


class IRScraper:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    def collect(self, companies: list[dict]) -> list[dict]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=36)  # slightly wider window
        results: list[dict] = []
        for company in companies:
            ir_url = company.get("ir_url")
            selectors = company.get("ir_selectors", {})
            if not ir_url or not selectors:
                continue
            try:
                items = self._scrape(company, ir_url, selectors, cutoff)
                results.extend(items)
            except Exception as exc:
                logger.warning("IR scrape error for %s: %s", company["name"], exc)
        return results

    def _scrape(
        self,
        company: dict,
        ir_url: str,
        selectors: dict,
        cutoff: datetime,
    ) -> list[dict]:
        resp = self.session.get(ir_url, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        list_sel = selectors.get("list", "")
        title_sel = selectors.get("title", "a")
        date_sel = selectors.get("date", "time")

        items = []
        containers = soup.select(list_sel) if list_sel else []
        for container in containers:
            title_tag = container.select_one(title_sel)
            date_tag = container.select_one(date_sel)

            if not title_tag:
                continue

            headline = title_tag.get_text(strip=True)
            href = title_tag.get("href", "")
            if href and not href.startswith("http"):
                from urllib.parse import urljoin
                href = urljoin(ir_url, href)

            date_text = date_tag.get_text(strip=True) if date_tag else ""
            published_at = _parse_date(date_text)

            if published_at and published_at < cutoff:
                continue

            items.append({
                "company": company["name"],
                "ticker": company["ticker"],
                "segment": company["segment"],
                "source_type": "ir_press_release",
                "headline": headline,
                "summary": headline,  # No body available without deeper scrape
                "url": href,
                "published_at": published_at.isoformat() if published_at else date_text,
                "source": f"{company['name']} IR",
            })
        return items


def _parse_date(text: str) -> datetime | None:
    """Attempt to parse common date formats found on IR pages."""
    formats = [
        "%B %d, %Y",       # March 06, 2026
        "%b %d, %Y",       # Mar 06, 2026
        "%Y-%m-%d",        # 2026-03-06
        "%m/%d/%Y",        # 03/06/2026
        "%d %B %Y",        # 06 March 2026
        "%b. %d, %Y",      # Mar. 06, 2026
    ]
    text = text.strip()
    for fmt in formats:
        try:
            dt = datetime.strptime(text, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None
