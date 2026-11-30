"""Webhooks: tell a merchant's server that a payment or refund changed."""

import time

import httpx

RETRY_DELAYS_S = [1, 5, 30]  # three retries, then the event waits in the dead-letter table
TIMEOUT_S = 5.0


def deliver(url: str, event: dict, sleep=time.sleep) -> bool:
    """POST the event, retrying with backoff. Return True once the merchant answers 2xx."""
    for delay in [0, *RETRY_DELAYS_S]:
        sleep(delay)
        try:
            response = httpx.post(url, json=event, timeout=TIMEOUT_S)
        except httpx.HTTPError:
            continue
        if 200 <= response.status_code < 300:
            return True
    return False
