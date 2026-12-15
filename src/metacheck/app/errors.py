"""Ошибки прикладного слоя. API переводит их в единый контракт ошибок."""

from __future__ import annotations


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Conflict(AppError):
    status_code = 409
    code = "conflict"


class InvalidFile(AppError):
    status_code = 422
    code = "invalid_file"


class PayloadTooLarge(AppError):
    status_code = 413
    code = "payload_too_large"
