"""The service clock. Every timestamp in the database is naive UTC."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ALMATY = ZoneInfo("Asia/Almaty")


def utc_now() -> datetime:
    """Return the current time as naive UTC, the form the database stores."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def now() -> datetime:
    """Return the current time in Almaty, naive, for statements and log lines people read."""
    return datetime.now(ALMATY).replace(tzinfo=None)
