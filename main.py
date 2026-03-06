#!/usr/bin/env python3
"""
Semiconductor Intel Daily Digest — Pipeline Orchestrator

Usage:
  python main.py                        # full run: collect → process → send
  python main.py --dry-run              # collect + process, print JSON, no email
  python main.py --preview              # collect + process, render HTML to ./digest_preview.html
  python main.py --send-test you@example.com   # send to one address only
  python main.py --skip-collect         # use cached ./last_raw_items.json
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

import yaml

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("main")

CONFIG_PATH = Path(__file__).parent / "config" / "companies.yaml"
CACHE_PATH = Path(__file__).parent / "last_raw_items.json"


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def collect(companies: list[dict]) -> list[dict]:
    """Run all collectors and return a merged flat list of items."""
    all_items: list[dict] = []

    # News
    news_key = os.environ.get("NEWS_API_KEY")
    if news_key:
        try:
            from collectors.news import NewsCollector
            logger.info("Collecting news...")
            collector = NewsCollector(api_key=news_key)
            items = collector.collect(companies)
            logger.info("  → %d news items", len(items))
            all_items.extend(items)
        except Exception as exc:
            logger.warning("News collection failed: %s", exc)
    else:
        logger.warning("NEWS_API_KEY not set — skipping news collection")

    # SEC EDGAR
    try:
        from collectors.sec_edgar import SECEdgarCollector
        logger.info("Collecting SEC EDGAR filings...")
        collector = SECEdgarCollector()
        items = collector.collect(companies)
        logger.info("  → %d EDGAR items", len(items))
        all_items.extend(items)
    except Exception as exc:
        logger.warning("EDGAR collection failed: %s", exc)

    # IR Scraper
    try:
        from collectors.ir_scraper import IRScraper
        logger.info("Scraping IR pages...")
        scraper = IRScraper()
        items = scraper.collect(companies)
        logger.info("  → %d IR press releases", len(items))
        all_items.extend(items)
    except Exception as exc:
        logger.warning("IR scraper failed: %s", exc)

    # Earnings
    av_key = os.environ.get("ALPHA_VANTAGE_API_KEY")
    if av_key:
        try:
            from collectors.earnings import EarningsCollector
            logger.info("Collecting earnings data...")
            collector = EarningsCollector(api_key=av_key)
            items = collector.collect(companies)
            logger.info("  → %d earnings items", len(items))
            all_items.extend(items)
        except Exception as exc:
            logger.warning("Earnings collection failed: %s", exc)
    else:
        logger.info("ALPHA_VANTAGE_API_KEY not set — skipping earnings collection")

    logger.info("Total raw items collected: %d", len(all_items))
    return all_items


def main() -> int:
    parser = argparse.ArgumentParser(description="Semiconductor Intel Daily Digest")
    parser.add_argument("--dry-run", action="store_true",
                        help="Collect + process, print JSON digest, no email")
    parser.add_argument("--preview", action="store_true",
                        help="Render HTML digest to digest_preview.html")
    parser.add_argument("--send-test", metavar="EMAIL",
                        help="Send digest to a single test email address")
    parser.add_argument("--skip-collect", action="store_true",
                        help="Skip collection, load from last_raw_items.json cache")
    args = parser.parse_args()

    # Load config
    config = load_config()
    companies = config.get("companies", [])
    logger.info("Loaded %d companies from config", len(companies))

    # ── Collection ─────────────────────────────────────────────────────────
    if args.skip_collect and CACHE_PATH.exists():
        logger.info("Loading cached items from %s", CACHE_PATH)
        with open(CACHE_PATH, encoding="utf-8") as f:
            raw_items = json.load(f)
        logger.info("Loaded %d cached items", len(raw_items))
    else:
        raw_items = collect(companies)
        # Cache for re-runs
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(raw_items, f, indent=2, default=str)
        logger.info("Cached raw items to %s", CACHE_PATH)

    # ── AI Processing ──────────────────────────────────────────────────────
    logger.info("Processing items with Claude...")
    from processors.summarizer import Summarizer
    summarizer = Summarizer()
    digest = summarizer.process(raw_items)

    # ── Output ─────────────────────────────────────────────────────────────
    if args.dry_run:
        print(json.dumps(digest, indent=2))
        logger.info("[DRY RUN] Done — no email sent")
        return 0

    from email.sender import EmailSender
    sender = EmailSender()

    if args.preview:
        html = sender.render_preview(digest)
        preview_path = Path("digest_preview.html")
        preview_path.write_text(html, encoding="utf-8")
        logger.info("Preview written to %s", preview_path.resolve())
        return 0

    if args.send_test:
        logger.info("Sending test email to %s", args.send_test)
        sent = sender.send(digest, test_email=args.send_test)
        logger.info("Test email sent: %d", sent)
        return 0

    # Production send
    sent = sender.send(digest)
    logger.info("Pipeline complete — %d emails delivered", sent)
    return 0 if sent >= 0 else 1


if __name__ == "__main__":
    sys.exit(main())
