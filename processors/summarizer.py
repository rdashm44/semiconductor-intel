"""AI processor — uses Claude API to deduplicate, categorize, and summarize items."""
from __future__ import annotations

import json
import logging
import os
from typing import Any

import anthropic

logger = logging.getLogger(__name__)

TOPICS = [
    {"id": "earnings", "label": "Earnings & Guidance"},
    {"id": "partnerships", "label": "Partnerships & Deals"},
    {"id": "ma", "label": "M&A"},
    {"id": "supply_chain", "label": "Supply Chain"},
    {"id": "macro", "label": "Macro & Policy"},
    {"id": "products", "label": "Products & Technology"},
]

SYSTEM_PROMPT = """\
You are an expert semiconductor industry analyst. You will receive a list of raw news items,
SEC filings, IR press releases, and earnings data about tracked semiconductor companies.

Your job is to:
1. Deduplicate items that refer to the same underlying event (keep the most informative version)
2. Categorize each item into exactly ONE of these topics:
   - earnings: Earnings reports, guidance, EPS results, revenue beats/misses, financial outlooks
   - partnerships: Strategic partnerships, licensing deals, supply agreements, joint ventures
   - ma: Mergers, acquisitions, divestitures, buyouts, takeover bids
   - supply_chain: Fab capacity, component shortages, inventory, logistics, new manufacturing facilities
   - macro: Government policy, export controls, tariffs, geopolitical events affecting semiconductors, subsidies (e.g., CHIPS Act)
   - products: New chip announcements, process node advances, architecture reveals, product launches, R&D breakthroughs
3. Write a concise 2-3 sentence summary for each item in plain English suitable for a busy executive
4. Flag items as "high_importance": true if they involve:
   - Earnings beats or misses exceeding 5%
   - M&A activity (any value)
   - Major government policy changes
   - Significant product launches (e.g., new process node, major architecture)
   - Partnerships with revenue implications > $1B

Return a JSON object with this exact structure:
{
  "digest": {
    "earnings": [
      {
        "company": "company name",
        "ticker": "TICK",
        "headline": "short headline",
        "summary": "2-3 sentence summary",
        "url": "source url",
        "published_at": "ISO date or date string",
        "source": "source name",
        "high_importance": false
      }
    ],
    "partnerships": [...],
    "ma": [...],
    "supply_chain": [...],
    "macro": [...],
    "products": [...]
  },
  "total_items": 42,
  "high_importance_count": 3
}

Only include topics that have at least one item. Return valid JSON only — no prose before or after.
"""


class Summarizer:
    def __init__(self, api_key: str | None = None) -> None:
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ.get("ANTHROPIC_API_KEY")
        )

    def process(self, raw_items: list[dict]) -> dict:
        """
        Takes flat list of raw collected items, returns structured digest dict.
        Falls back gracefully if no items or API error.
        """
        if not raw_items:
            logger.info("No items to process")
            return _empty_digest()

        logger.info("Sending %d raw items to Claude for processing", len(raw_items))

        # Truncate to avoid massive token bills — keep the 200 most recent
        items_to_send = raw_items[:200]
        user_content = json.dumps(items_to_send, indent=2, default=str)

        try:
            with self.client.messages.stream(
                model="claude-sonnet-4-6",
                max_tokens=8192,
                system=SYSTEM_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            f"Here are {len(items_to_send)} raw semiconductor industry items "
                            f"collected in the last 24 hours. Please process them according to "
                            f"your instructions.\n\n"
                            f"<raw_items>\n{user_content}\n</raw_items>"
                        ),
                    }
                ],
            ) as stream:
                response = stream.get_final_message()

            text = next(
                (b.text for b in response.content if b.type == "text"), ""
            )
            result = _parse_json_response(text)
            logger.info(
                "Processed %d items → %d categorized, %d high importance",
                len(items_to_send),
                result.get("total_items", 0),
                result.get("high_importance_count", 0),
            )
            return result

        except anthropic.APIError as exc:
            logger.error("Claude API error: %s", exc)
            return _empty_digest()
        except (json.JSONDecodeError, KeyError, ValueError) as exc:
            logger.error("Failed to parse Claude response: %s", exc)
            return _empty_digest()


def _parse_json_response(text: str) -> dict:
    """Extract and parse JSON from Claude's response, handling markdown code fences."""
    text = text.strip()
    # Strip ```json ... ``` fences if present
    if text.startswith("```"):
        lines = text.splitlines()
        # Remove first and last fence lines
        inner = lines[1:-1] if lines[-1].strip().startswith("```") else lines[1:]
        text = "\n".join(inner)
    data = json.loads(text)
    # Validate expected structure
    if "digest" not in data:
        raise ValueError("Missing 'digest' key in response")
    return data


def _empty_digest() -> dict:
    return {
        "digest": {topic["id"]: [] for topic in TOPICS},
        "total_items": 0,
        "high_importance_count": 0,
    }
