"""Errors the API turns into HTTP responses."""


class NotFound(Exception):
    """404. Also used when the caller may not see the resource, so its existence never leaks."""


class Conflict(Exception):
    """409: the request clashes with the resource's current state."""


class Invalid(Exception):
    """422: the request is well formed but not allowed."""


class UpstreamError(Exception):
    """502: the acquirer or another provider failed or timed out."""
