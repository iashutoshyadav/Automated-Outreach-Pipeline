"""
Stage 4 — Brevo: Send a personalized cold-outreach email to each contact.

API docs: https://developers.brevo.com/reference/send-a-transactional-email
Auth:     api-key header
Endpoint: POST https://api.brevo.com/v3/smtp/email
"""

import logging
from typing import List

from config import config
from models import Contact, SendResult
from utils.http import RateLimiter, request, APIError

logger = logging.getLogger(__name__)

_rl = RateLimiter(config.BREVO_RATE_LIMIT)

_SEND_URL = f"{config.BREVO_BASE_URL}/smtp/email"

_HEADERS = {
    "api-key": config.BREVO_API_KEY,
    "Content-Type": "application/json",
    "Accept": "application/json",
}


def _subject(contact: Contact) -> str:
    return f"Quick question, {contact.first_name or contact.display_name}"


def _html_body(contact: Contact) -> str:
    name = contact.first_name or contact.display_name
    company = contact.company_name or contact.company_domain
    industry = f" in the {contact.company_industry} space" if contact.company_industry else ""
    title_line = f"As {contact.title} at {company}" if contact.title else f"At {company}"

    return f"""
<p>Hi {name},</p>

<p>I came across {company} while researching fast-growing companies{industry} — and what you're building caught my attention.</p>

<p>{title_line}, you're likely thinking about how to scale operations without proportionally scaling headcount.
That's exactly the problem our platform solves — we automate repetitive workflows so your team can focus on the work that actually moves the needle.</p>

<p>Would you be open to a 15-minute call to see if there's a fit? No deck, no pitch — just a honest conversation.</p>

<p>Best,<br>
{config.SENDER_NAME}<br>
<a href="mailto:{config.SENDER_EMAIL}">{config.SENDER_EMAIL}</a></p>
""".strip()


def _text_body(contact: Contact) -> str:
    name = contact.first_name or contact.display_name
    company = contact.company_name or contact.company_domain
    industry = f" in the {contact.company_industry} space" if contact.company_industry else ""
    title_line = f"As {contact.title} at {company}" if contact.title else f"At {company}"

    return (
        f"Hi {name},\n\n"
        f"I came across {company} while researching fast-growing companies{industry} — "
        "and what you're building caught my attention.\n\n"
        f"{title_line}, you're likely thinking about how to scale operations without proportionally "
        "scaling headcount. That's exactly the problem our platform solves — we automate repetitive "
        "workflows so your team can focus on the work that actually moves the needle.\n\n"
        "Would you be open to a 15-minute call to see if there's a fit? "
        "No deck, no pitch — just a honest conversation.\n\n"
        f"Best,\n{config.SENDER_NAME}\n{config.SENDER_EMAIL}"
    )


def send_outreach(contacts: List[Contact]) -> List[SendResult]:
    """
    Send one personalized email per contact. Returns a SendResult for every
    contact regardless of outcome so the caller can build a full audit CSV.
    """
    results: List[SendResult] = []

    for contact in contacts:
        if not contact.email:
            results.append(SendResult(contact=contact, status="skipped", error="no email resolved"))
            continue
        if "*" in contact.email:
            results.append(SendResult(contact=contact, status="skipped", error="email masked (Prospeo free tier — upgrade for full emails)"))
            continue

        payload = {
            "sender": {
                "name": config.SENDER_NAME,
                "email": config.SENDER_EMAIL,
            },
            "to": [{"email": contact.email, "name": contact.display_name}],
            "subject": _subject(contact),
            "htmlContent": _html_body(contact),
            "textContent": _text_body(contact),
            "tags": ["outreach-pipeline"],
        }

        try:
            resp = request("POST", _SEND_URL, headers=_HEADERS, json=payload, rate_limiter=_rl)
            message_id = resp.json().get("messageId", "")
            results.append(SendResult(contact=contact, status="sent", message_id=message_id))
            logger.info("  Sent → %s (%s)", contact.email, contact.display_name)
        except APIError as exc:
            results.append(SendResult(contact=contact, status="failed", error=str(exc)))
            logger.warning("  Failed → %s: %s", contact.email, exc)

    sent = sum(1 for r in results if r.status == "sent")
    failed = sum(1 for r in results if r.status == "failed")
    skipped = sum(1 for r in results if r.status == "skipped")
    logger.info("Brevo: %d sent, %d failed, %d skipped", sent, failed, skipped)
    return results
