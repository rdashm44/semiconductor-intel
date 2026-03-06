"""SEC EDGAR collector — free REST API, no key required."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

logger = logging.getLogger(__name__)

EDGAR_SEARCH = "https://efts.sec.gov/LATEST/search-index"
EDGAR_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"
EDGAR_FILING_URL = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type={form}&dateb=&owner=include&count=5"

TARGET_FORMS = {"8-K", "10-Q", "10-K"}

HEADERS = {
    "User-Agent": "SemiconductorIntelDigest contact@example.com",
    "Accept-Encoding": "gzip, deflate",
}


class SECEdgarCollector:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    def collect(self, companies: list[dict]) -> list[dict]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        filings: list[dict] = []
        for company in companies:
            cik = company.get("cik")
            if not cik:
                logger.debug("No CIK for %s, skipping EDGAR", company["name"])
                continue
            try:
                items = self._fetch_recent(cik, company, cutoff)
                filings.extend(items)
            except Exception as exc:
                logger.warning("EDGAR error for %s: %s", company["name"], exc)
        return filings

    def _fetch_recent(self, cik: str, company: dict, cutoff: datetime) -> list[dict]:
        padded_cik = cik.lstrip("0").zfill(10)
        url = EDGAR_SUBMISSIONS.format(cik=padded_cik)
        resp = self.session.get(url, timeout=20)
        resp.raise_for_status()
        data = resp.json()

        filings_data = data.get("filings", {}).get("recent", {})
        forms = filings_data.get("form", [])
        dates = filings_data.get("filingDate", [])
        accessions = filings_data.get("accessionNumber", [])
        descriptions = filings_data.get("primaryDocument", [])

        results = []
        for form, date_str, accession, doc in zip(forms, dates, accessions, descriptions):
            if form not in TARGET_FORMS:
                continue
            try:
                filed_dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if filed_dt < cutoff:
                continue

            accession_clean = accession.replace("-", "")
            filing_url = (
                f"https://www.sec.gov/Archives/edgar/data/"
                f"{int(cik)}/{accession_clean}/{doc}"
            )
            results.append({
                "company": company["name"],
                "ticker": company["ticker"],
                "segment": company["segment"],
                "source_type": "sec_edgar",
                "form_type": form,
                "filed_date": date_str,
                "headline": f"{company['name']} files {form} with SEC",
                "summary": f"{company['name']} ({company['ticker']}) filed a {form} on {date_str}.",
                "url": filing_url,
                "published_at": date_str,
                "source": "SEC EDGAR",
            })
        return results
