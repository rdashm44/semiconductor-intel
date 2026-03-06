"""Earnings collector — Alpha Vantage earnings calendar + EPS results."""
from __future__ import annotations

import logging
import os
from datetime import date, timedelta
from typing import Any

import requests

logger = logging.getLogger(__name__)

ALPHA_VANTAGE_BASE = "https://www.alphavantage.co/query"


class EarningsCollector:
    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("ALPHA_VANTAGE_API_KEY")
        if not self.api_key:
            logger.warning("ALPHA_VANTAGE_API_KEY not set — earnings collector disabled")
        self.session = requests.Session()

    def collect(self, companies: list[dict]) -> list[dict]:
        if not self.api_key:
            return []

        today = date.today()
        window_start = today - timedelta(days=2)
        window_end = today + timedelta(days=7)  # also include upcoming

        results: list[dict] = []
        tickers = [c["ticker"] for c in companies if c.get("ticker")]

        # Alpha Vantage earnings calendar (free tier: 25 req/day)
        try:
            calendar_items = self._fetch_calendar(window_start, window_end)
        except Exception as exc:
            logger.warning("Alpha Vantage calendar error: %s", exc)
            return []

        ticker_map = {c["ticker"]: c for c in companies}
        for item in calendar_items:
            ticker = item.get("symbol", "")
            if ticker not in ticker_map:
                continue
            company = ticker_map[ticker]
            report_date = item.get("reportDate", "")
            estimate = item.get("estimate", "N/A")
            currency = item.get("currency", "USD")

            headline = f"{company['name']} ({ticker}) earnings report: {report_date}"
            summary = (
                f"{company['name']} is scheduled to report earnings on {report_date}. "
                f"Analyst EPS estimate: {estimate} {currency}."
            )

            # Try to fetch actual EPS if already reported
            if report_date <= str(today):
                try:
                    actual = self._fetch_actual_eps(ticker)
                    if actual:
                        eps_actual = actual.get("reportedEPS", "N/A")
                        eps_est = actual.get("estimatedEPS", "N/A")
                        surprise_pct = actual.get("surprisePercentage", "N/A")
                        summary = (
                            f"{company['name']} reported Q earnings on {report_date}. "
                            f"EPS: {eps_actual} vs estimate {eps_est} "
                            f"({'beat' if _is_beat(eps_actual, eps_est) else 'missed'}, "
                            f"{surprise_pct}% surprise)."
                        )
                        headline = f"{company['name']} earnings: EPS {eps_actual} vs est. {eps_est}"
                except Exception as exc:
                    logger.debug("Could not fetch actual EPS for %s: %s", ticker, exc)

            results.append({
                "company": company["name"],
                "ticker": ticker,
                "segment": company["segment"],
                "source_type": "earnings",
                "headline": headline,
                "summary": summary,
                "url": f"https://finance.yahoo.com/quote/{ticker}/financials",
                "published_at": report_date,
                "source": "Alpha Vantage / Earnings Calendar",
            })

        return results

    def _fetch_calendar(self, start: date, end: date) -> list[dict]:
        params = {
            "function": "EARNINGS_CALENDAR",
            "horizon": "3month",
            "apikey": self.api_key,
        }
        resp = self.session.get(ALPHA_VANTAGE_BASE, params=params, timeout=20)
        resp.raise_for_status()
        # Returns CSV
        lines = resp.text.strip().splitlines()
        if len(lines) < 2:
            return []
        headers = [h.strip() for h in lines[0].split(",")]
        results = []
        for line in lines[1:]:
            values = [v.strip() for v in line.split(",")]
            item = dict(zip(headers, values))
            report_date_str = item.get("reportDate", "")
            try:
                rd = date.fromisoformat(report_date_str)
            except ValueError:
                continue
            if start <= rd <= end:
                results.append(item)
        return results

    def _fetch_actual_eps(self, ticker: str) -> dict | None:
        params = {
            "function": "EARNINGS",
            "symbol": ticker,
            "apikey": self.api_key,
        }
        resp = self.session.get(ALPHA_VANTAGE_BASE, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        quarterly = data.get("quarterlyEarnings", [])
        if quarterly:
            return quarterly[0]  # most recent
        return None


def _is_beat(actual: str, estimate: str) -> bool:
    try:
        return float(actual) > float(estimate)
    except (ValueError, TypeError):
        return False
