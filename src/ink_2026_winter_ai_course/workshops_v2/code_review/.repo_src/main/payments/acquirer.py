"""Client for the card acquirer's API. Every call has a timeout, and every call that moves money
sends an idempotency key, so a retry never charges or refunds twice."""

import httpx

from payments.errors import UpstreamError

BASE_URL = "https://api.acquirer.example/v2"
TIMEOUT_S = 10.0
MAX_ATTEMPTS = 3  # timeouts only; a 4xx or 5xx answer is never retried


def _post(path: str, body: dict, idempotency_key: str) -> dict:
    last: Exception | None = None
    for _ in range(MAX_ATTEMPTS):
        try:
            response = httpx.post(
                f"{BASE_URL}{path}",
                json=body,
                headers={"Idempotency-Key": idempotency_key},
                timeout=TIMEOUT_S,
            )
        except httpx.TimeoutException as exc:
            last = exc
            continue
        if response.status_code >= 400:
            raise UpstreamError(f"acquirer {path}: {response.status_code}")
        return response.json()
    raise UpstreamError(f"acquirer {path}: timed out {MAX_ATTEMPTS} times") from last


def capture(acquirer_ref: str, amount_minor: int, idempotency_key: str) -> dict:
    return _post(f"/payments/{acquirer_ref}/capture", {"amount": amount_minor}, idempotency_key)


def refund(acquirer_ref: str, amount_minor: int, idempotency_key: str) -> dict:
    return _post(f"/payments/{acquirer_ref}/refunds", {"amount": amount_minor}, idempotency_key)


def get_status(acquirer_ref: str) -> str:
    try:
        response = httpx.get(f"{BASE_URL}/payments/{acquirer_ref}", timeout=TIMEOUT_S)
    except httpx.TimeoutException as exc:
        raise UpstreamError("acquirer status: timed out") from exc
    if response.status_code >= 400:
        raise UpstreamError(f"acquirer status: {response.status_code}")
    return response.json()["status"]
