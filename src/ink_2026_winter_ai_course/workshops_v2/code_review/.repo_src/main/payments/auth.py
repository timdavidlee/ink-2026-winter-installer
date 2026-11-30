"""Who is calling. Every merchant endpoint resolves the caller first, then loads only what the
caller owns."""

import sqlite3
from dataclasses import dataclass

from fastapi import Header

from payments import db
from payments.errors import NotFound
from payments.models import Payment


@dataclass(frozen=True)
class Caller:
    merchant_id: str
    scopes: frozenset[str]


def current_merchant(authorization: str = Header(...)) -> Caller:
    """Resolve the merchant from its API key (FastAPI dependency)."""
    return _lookup_api_key(authorization.removeprefix("Bearer "))


def _lookup_api_key(key: str) -> Caller:
    # Keys are checked against the key store; see ops/api_keys.md.
    from payments.keystore import resolve

    return resolve(key)


def load_owned_payment(conn: sqlite3.Connection, caller: Caller, payment_id: str) -> Payment:
    """Return the payment if the caller owns it. Another merchant's payment reads as not found."""
    payment = db.get_payment(conn, payment_id)
    if payment is None or payment.merchant_id != caller.merchant_id:
        raise NotFound(f"no payment {payment_id}")
    return payment
