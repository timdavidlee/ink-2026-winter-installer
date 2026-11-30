"""API keys. A key belongs to one merchant and carries scopes."""

from payments.auth import Caller
from payments.errors import NotFound

_KEYS: dict[str, Caller] = {}


def register(key: str, caller: Caller) -> None:
    _KEYS[key] = caller


def resolve(key: str) -> Caller:
    caller = _KEYS.get(key)
    if caller is None:
        raise NotFound("unknown API key")
    return caller
