"""SendGrid email sender — reads subscribers.csv, sends digest."""
from __future__ import annotations

import csv
import logging
import os
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail, To

logger = logging.getLogger(__name__)

SUBSCRIBERS_PATH = Path(__file__).parent.parent / "subscribers" / "subscribers.csv"
TEMPLATES_DIR = Path(__file__).parent / "templates"


class EmailSender:
    def __init__(self, api_key: str | None = None, from_email: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("SENDGRID_API_KEY")
        if not self.api_key:
            raise ValueError("SENDGRID_API_KEY not set")
        self.from_email = from_email or os.environ.get(
            "DIGEST_FROM_EMAIL", "digest@semiconductor-intel.com"
        )
        self.from_name = os.environ.get("DIGEST_FROM_NAME", "Semiconductor Intel Daily")
        self.jinja = Environment(
            loader=FileSystemLoader(str(TEMPLATES_DIR)),
            autoescape=select_autoescape(["html"]),
        )

    def send(
        self,
        digest: dict,
        test_email: str | None = None,
        dry_run: bool = False,
    ) -> int:
        """
        Render and send the digest email.
        - test_email: send to single address only
        - dry_run: render but don't send
        Returns number of emails sent (or 0 for dry_run).
        """
        subscribers = self._load_subscribers()
        if test_email:
            subscribers = [{"email": test_email, "name": "Test User"}]

        if not subscribers:
            logger.warning("No subscribers found — nothing to send")
            return 0

        html_body = self._render(digest)

        if dry_run:
            logger.info("[DRY RUN] Would send to %d subscriber(s)", len(subscribers))
            return 0

        client = SendGridAPIClient(self.api_key)
        sent = 0
        today = datetime.utcnow().strftime("%B %d, %Y")
        subject = f"Semiconductor Intel Daily Digest — {today}"

        for sub in subscribers:
            try:
                message = Mail(
                    from_email=(self.from_email, self.from_name),
                    to_emails=To(sub["email"], sub.get("name", "")),
                    subject=subject,
                    html_content=html_body,
                )
                response = client.send(message)
                if response.status_code in (200, 202):
                    sent += 1
                    logger.debug("Sent to %s", sub["email"])
                else:
                    logger.warning(
                        "Unexpected status %s sending to %s",
                        response.status_code,
                        sub["email"],
                    )
            except Exception as exc:
                logger.error("Failed to send to %s: %s", sub["email"], exc)

        logger.info("Sent digest to %d/%d subscribers", sent, len(subscribers))
        return sent

    def render_preview(self, digest: dict) -> str:
        """Return rendered HTML for local preview."""
        return self._render(digest)

    def _render(self, digest: dict) -> str:
        template = self.jinja.get_template("digest.html.j2")
        date_str = datetime.utcnow().strftime("%A, %B %d, %Y")
        return template.render(
            digest=digest.get("digest", {}),
            date=date_str,
            total_items=digest.get("total_items", 0),
            high_importance_count=digest.get("high_importance_count", 0),
            unsubscribe_url=os.environ.get("UNSUBSCRIBE_URL", "#unsubscribe"),
        )

    def _load_subscribers(self) -> list[dict]:
        if not SUBSCRIBERS_PATH.exists():
            logger.warning("subscribers.csv not found at %s", SUBSCRIBERS_PATH)
            return []
        subscribers = []
        with open(SUBSCRIBERS_PATH, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                email = row.get("email", "").strip()
                if email and "@" in email:
                    subscribers.append({
                        "email": email,
                        "name": row.get("name", "").strip(),
                    })
        return subscribers
