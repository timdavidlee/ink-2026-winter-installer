"""API keys. A key belongs to one merchant and carries scopes."""

from payments.auth import ApiCaller
from payments.errors import NotFound

_KEYS: dict[str, ApiCaller] = {}


def register(key: str, caller: ApiCaller) -> None:
    _KEYS[key] = caller


def resolve(key: str) -> ApiCaller:
    caller = _KEYS.get(key)
    if caller is None:
        raise NotFound("unknown API key")
    return caller
