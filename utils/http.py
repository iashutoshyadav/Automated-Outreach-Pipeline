import time
import logging
from typing import Any, Dict, Optional

import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)
logger = logging.getLogger(__name__)
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}

class RateLimiter:
    def __init__(self, min_interval: float):
        self._min_interval = min_interval
        self._last_call: float = 0.0
    def wait(self) -> None:
        elapsed = time.monotonic() - self._last_call
        gap = self._min_interval - elapsed
        if gap > 0:
            time.sleep(gap)
        self._last_call = time.monotonic()

class APIError(Exception):
    def __init__(self, status_code: int, body: str, url: str):
        self.status_code = status_code
        self.body = body
        self.url = url
        super().__init__(f"HTTP {status_code} from {url}: {body[:200]}")

class RetryableAPIError(APIError):
    pass
def _raise_for_status(response: requests.Response) -> None:
    if response.status_code in _RETRYABLE_STATUS:
        raise RetryableAPIError(response.status_code, response.text, response.url)
    if not response.ok:
        raise APIError(response.status_code, response.text, response.url)
@retry(
    retry=retry_if_exception_type((RetryableAPIError, requests.exceptions.ConnectionError, requests.exceptions.Timeout)),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
def request(
    method: str,
    url: str,
    headers: Dict[str, str],
    json: Optional[Dict[str, Any]] = None,
    params: Optional[Dict[str, Any]] = None,
    rate_limiter: Optional[RateLimiter] = None,
    timeout: int = 30,
) -> requests.Response:
    if rate_limiter:
        rate_limiter.wait()
    response = requests.request(
        method=method,
        url=url,
        headers=headers,
        json=json,
        params=params,
        timeout=timeout,
    )
    if response.status_code == 429:
        retry_after = int(response.headers.get("Retry-After", 60))
        logger.warning("Rate limited by %s — sleeping %ds", url, retry_after)
        time.sleep(retry_after)
        raise RetryableAPIError(429, response.text, response.url)
    _raise_for_status(response)
    return response
