"""One error type for every route. Rendered as {"error": {"code", "message"}, "request_id"}."""
from __future__ import annotations


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
