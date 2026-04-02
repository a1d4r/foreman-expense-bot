"""Custom exceptions for Google API operations."""


class GoogleAPIError(Exception):
    """Raised when a Google API call fails after all retries are exhausted.

    Wraps the underlying ``aiogoogle.HTTPError`` or ``aiohttp.ClientConnectionError``
    so that callers can catch a single, typed exception instead of bare ``Exception``.
    """

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
