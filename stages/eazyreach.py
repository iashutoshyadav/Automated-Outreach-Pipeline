"""
Stage 3 — Email Resolution via Prospeo: Resolve LinkedIn URLs to work emails.

Uses Prospeo's linkedin-email-finder endpoint (replaces Eazyreach per FAQ).
API: POST https://api.prospeo.io/linkedin-email-finder
Auth: X-KEY header
Body: {"url": "<linkedin_url>"}
Response: {"error": false, "email": {"email": "...", "email_status": "verified"}}
"""

import logging
from typing import List

import requests as _requests

from config import config
from models import Contact
from utils.http import RateLimiter, request, APIError

logger = logging.getLogger(__name__)

_rl = RateLimiter(config.PROSPEO_RATE_LIMIT)

_EMAIL_URL = f"{config.PROSPEO_BASE_URL}/linkedin-email-finder"

_HEADERS = {
    "X-KEY": config.PROSPEO_API_KEY,
    "Content-Type": "application/json",
}


def _resolve_single(contact: Contact) -> Contact:
    payload = {"url": contact.linkedin_url}

    try:
        resp = request("POST", _EMAIL_URL, headers=_HEADERS, json=payload, rate_limiter=_rl)
        data = resp.json()
    except (APIError, _requests.exceptions.ConnectionError, _requests.exceptions.Timeout) as exc:
        logger.warning("Email-finder failed for %s: %s", contact.linkedin_url, exc)
        return contact

    if data.get("error"):
        logger.debug("  %s → no email found", contact.linkedin_url)
        return contact

    email_obj = data.get("email", {})
    if isinstance(email_obj, str):
        contact.email = email_obj.lower().strip() or None
        contact.email_verified = False
    elif isinstance(email_obj, dict):
        contact.email = email_obj.get("email", "").lower().strip() or None
        status = email_obj.get("email_status", "")
        contact.email_verified = status in ("verified", "valid")

    if contact.email:
        logger.debug("  %s → %s (verified=%s)", contact.linkedin_url, contact.email, contact.email_verified)
    return contact


def resolve_emails(contacts: List[Contact]) -> List[Contact]:
    """
    For each contact still missing an email, call Prospeo's linkedin-email-finder.
    Contacts with emails already resolved in Stage 2 are skipped.
    """
    for i, contact in enumerate(contacts):
        if contact.email:
            continue  # already resolved in Stage 2
        if not contact.linkedin_url:
            logger.warning("Contact %s has no LinkedIn URL — skipping", contact.display_name)
            continue
        contacts[i] = _resolve_single(contact)

    resolved = sum(1 for c in contacts if c.email)
    logger.info("Email resolution: %d / %d contacts have emails", resolved, len(contacts))
    return contacts
