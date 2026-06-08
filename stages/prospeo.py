"""
Stage 2 — Prospeo: Find C-suite / VP decision-makers for a list of domains.

API docs: https://prospeo.io/api-docs/search-person
Auth: X-KEY header
Endpoint: POST https://api.prospeo.io/search-person
Emails already present in the response are captured here; any gaps are filled in Stage 3.
"""

import logging
import re
from typing import List
from urllib.parse import quote, urlparse, urlunparse

import requests as _requests

from config import config
from models import Company, Contact
from utils.http import RateLimiter, request, APIError, RetryableAPIError

logger = logging.getLogger(__name__)

_rl = RateLimiter(config.PROSPEO_RATE_LIMIT)

_HEADERS = {
    "X-KEY": config.PROSPEO_API_KEY,
    "Content-Type": "application/json",
}

_SEARCH_URL = f"{config.PROSPEO_BASE_URL}/search-person"

_LINKEDIN_RE = re.compile(r"^https?://(www\.)?linkedin\.com/in/[^?#]+$")


def _clean_linkedin_url(url: str) -> str:
    """Percent-encode non-ASCII chars (emojis, etc.) in LinkedIn profile URLs."""
    if not url:
        return url
    try:
        parsed = urlparse(url)
        clean_path = quote(parsed.path, safe="/-_.")
        return urlunparse(parsed._replace(path=clean_path))
    except Exception:
        return url


def _fetch_page(domain: str, page: int) -> dict:
    payload = {
        "page": page,
        "filters": {
            "company": {
                "websites": {
                    "include": [domain],
                }
            },
            "person_seniority": {
                "include": config.SENIORITY_LEVELS,
            },
        },
    }
    _rl.wait()
    resp = _requests.post(_SEARCH_URL, headers=_HEADERS, json=payload, timeout=30)
    if resp.status_code == 429:
        raise APIError(429, resp.text, _SEARCH_URL)
    if not resp.ok:
        raise APIError(resp.status_code, resp.text, _SEARCH_URL)
    return resp.json()


def find_decision_makers(companies: List[Company]) -> List[Contact]:
    """
    For each company domain, pull up to PROSPEO_MAX_CONTACTS_PER_DOMAIN
    C-suite / VP contacts with their LinkedIn URLs.
    """
    contacts: List[Contact] = []
    seen_linkedin: set = set()

    for company in companies:
        domain = company.domain
        domain_contacts: List[Contact] = []

        try:
            data = _fetch_page(domain, page=1)
        except (APIError, _requests.exceptions.ConnectionError, _requests.exceptions.Timeout) as exc:
            logger.warning("Prospeo failed for %s: %s", domain, exc)
            continue

        results = data.get("results", [])
        for item in results:
            if len(domain_contacts) >= config.PROSPEO_MAX_CONTACTS_PER_DOMAIN:
                break

            person = item.get("person", {})
            comp = item.get("company", {})
            linkedin = _clean_linkedin_url(person.get("linkedin_url", ""))

            if not linkedin or not _LINKEDIN_RE.match(linkedin) or linkedin in seen_linkedin:
                continue

            # Extract email if already present in the search-person response
            email_data = person.get("email", None)
            email = ""
            email_verified = False
            if isinstance(email_data, str):
                email = email_data.lower().strip()
            elif isinstance(email_data, dict):
                email = email_data.get("email", "").lower().strip()
                status = email_data.get("status", email_data.get("email_status", ""))
                email_verified = status.upper() in ("VERIFIED", "VALID", "verified", "valid")

            contact = Contact(
                first_name=person.get("first_name", ""),
                last_name=person.get("last_name", ""),
                full_name=person.get("full_name", ""),
                title=person.get("current_job_title", ""),
                linkedin_url=linkedin,
                company_domain=domain,
                company_name=comp.get("name", company.name),
                company_industry=comp.get("industry", company.industry),
                email=email or None,
                email_verified=email_verified,
            )
            seen_linkedin.add(linkedin)
            domain_contacts.append(contact)

        contacts.extend(domain_contacts)
        logger.info("  %s → %d contact(s)", domain, len(domain_contacts))

    logger.info("Prospeo total: %d contacts across %d companies", len(contacts), len(companies))
    return contacts
