"""
Stage 1 — Ocean.io: Find lookalike companies from a seed domain.

API: POST https://api.ocean.io/v3/search/companies
Auth: x-api-token header
Docs: https://api.ocean.io/openapi.json  (full OpenAPI spec)
"""

import logging
from typing import List

from config import config
from models import Company
from utils.http import RateLimiter, request, APIError

logger = logging.getLogger(__name__)

_rl = RateLimiter(config.OCEAN_RATE_LIMIT)

_HEADERS = {
    "x-api-token": config.OCEAN_API_KEY,
    "Content-Type": "application/json",
    "Accept": "application/json",
}

_URL = f"{config.OCEAN_BASE_URL}/v3/search/companies"


def find_lookalikes(seed_domain: str) -> List[Company]:
    """
    Call Ocean.io to get companies similar to seed_domain.
    Uses the companiesFilters.lookalikeDomains filter (AI semantic similarity).
    """
    payload = {
        "size": config.OCEAN_MAX_COMPANIES,
        "companiesFilters": {
            "lookalikeDomains": [seed_domain],
            "excludeDomains": [seed_domain],
        },
        "fields": ["domain", "name", "industries", "employeeCountLinkedin", "primaryCountry"],
    }

    try:
        resp = request("POST", _URL, headers=_HEADERS, json=payload, rate_limiter=_rl)
        data = resp.json()
    except APIError as exc:
        logger.error("Ocean.io request failed: %s", exc)
        return []

    companies: List[Company] = []
    for item in data.get("companies", []):
        co = item.get("company", item)  # response wraps each entry under a "company" key
        domain = co.get("domain", "").lower().strip()
        if not domain:
            continue

        industries = co.get("industries", [])
        industry = industries[0] if industries else ""

        companies.append(
            Company(
                domain=domain,
                name=co.get("name", ""),
                industry=industry,
                employee_count=co.get("employeeCountLinkedin", 0) or 0,
                country=co.get("primaryCountry", ""),
            )
        )

    logger.info("Ocean.io returned %d lookalike companies", len(companies))
    return companies
