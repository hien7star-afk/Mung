"""Shared HTTP utilities for storefront crawling: headers, rate limiting, retry/backoff.

No existing 도매매/도매꾹 crawler was found in this repository to reuse utilities
from (it was empty at the start of this project), so this module is the common
base collectors/search_collector.py builds on. If a domestic-sourcing crawler is
added to this repo later, its request/retry helpers should be reconciled with
this module rather than duplicated.
"""
import logging
import time
from typing import Optional

import requests

logger = logging.getLogger(__name__)


def build_headers(config: dict) -> dict:
    """Build request headers from a country config (config/<country>.json)."""
    return {
        "User-Agent": config.get("user_agent", "Mozilla/5.0"),
        "Accept": "application/json",
        "Accept-Language": config.get("language", "en"),
    }


def request_with_retry(url: str, config: dict, params: Optional[dict] = None) -> Optional[dict]:
    """GET a URL using the config's timeout/retry/backoff/delay settings.

    Returns the parsed JSON body, or None if every attempt failed.
    """
    max_retries = config.get("max_retries", 3)
    backoff_sec = config.get("retry_backoff_sec", 3.0)
    timeout_sec = config.get("timeout_sec", 10)
    delay_sec = config.get("request_delay_sec", 2.0)
    headers = build_headers(config)

    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=timeout_sec)
            resp.raise_for_status()
            time.sleep(delay_sec)  # be polite between requests regardless of outcome
            return resp.json()
        except requests.RequestException as exc:
            logger.warning("Request failed (attempt %d/%d) for %s: %s", attempt, max_retries, url, exc)
            if attempt < max_retries:
                time.sleep(backoff_sec * attempt)

    logger.error("Request permanently failed after %d attempts: %s", max_retries, url)
    return None
