"""A payment's current status, read from the acquirer, which is the source of truth.

Reads go through a short cache: the dashboard polls the status of every payment on screen every
few seconds, and the acquirer allows us 50 status calls a second.
"""

import time

from payments import acquirer
from payments.models import Payment

CACHE_TTL_S = 300.0

_cache: dict[str, tuple[float, str]] = {}


def payment_status(payment: Payment) -> str:
    """Ask the acquirer for the payment's status, at most once every CACHE_TTL_S seconds."""
    cached = _cache.get(payment.acquirer_ref)
    if cached is not None and time.monotonic() - cached[0] < CACHE_TTL_S:
        return cached[1]
    status = acquirer.get_status(payment.acquirer_ref)
    _cache[payment.acquirer_ref] = (time.monotonic(), status)
    return status
