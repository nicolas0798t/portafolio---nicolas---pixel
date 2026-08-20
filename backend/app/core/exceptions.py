from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    FORBIDDEN = "FORBIDDEN"
    INVALID_QUERY = "INVALID_QUERY"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    SOURCE_TIMEOUT = "SOURCE_TIMEOUT"
    LICENSE_RESTRICTED = "LICENSE_RESTRICTED"
    DOCUMENT_NOT_FOUND = "DOCUMENT_NOT_FOUND"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    UNGROUNDED_CLAIM = "UNGROUNDED_CLAIM"
    PHYSICIAN_VERIFICATION_REQUIRED = "PHYSICIAN_VERIFICATION_REQUIRED"
    VALIDATION_NOT_ALLOWED = "VALIDATION_NOT_ALLOWED"
    RATE_LIMITED = "RATE_LIMITED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


DEFAULT_STATUS_CODES: dict[ErrorCode, int] = {
    ErrorCode.AUTHENTICATION_REQUIRED: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.INVALID_QUERY: 422,
    ErrorCode.SOURCE_UNAVAILABLE: 503,
    ErrorCode.SOURCE_TIMEOUT: 504,
    ErrorCode.LICENSE_RESTRICTED: 403,
    ErrorCode.DOCUMENT_NOT_FOUND: 404,
    ErrorCode.INSUFFICIENT_EVIDENCE: 422,
    ErrorCode.CONFLICTING_EVIDENCE: 409,
    ErrorCode.UNGROUNDED_CLAIM: 422,
    ErrorCode.PHYSICIAN_VERIFICATION_REQUIRED: 403,
    ErrorCode.VALIDATION_NOT_ALLOWED: 403,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.INTERNAL_ERROR: 500,
}


class MedvantaError(Exception):
    """Base application error carrying a stable machine readable code."""

    code: ErrorCode = ErrorCode.INTERNAL_ERROR

    def __init__(
        self,
        message: str,
        *,
        code: ErrorCode | None = None,
        details: dict[str, Any] | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        self.details = details or {}
        self.status_code = status_code or DEFAULT_STATUS_CODES[self.code]


class AuthenticationRequiredError(MedvantaError):
    code = ErrorCode.AUTHENTICATION_REQUIRED


class ForbiddenError(MedvantaError):
    code = ErrorCode.FORBIDDEN


class InvalidQueryError(MedvantaError):
    code = ErrorCode.INVALID_QUERY


class SourceUnavailableError(MedvantaError):
    code = ErrorCode.SOURCE_UNAVAILABLE


class SourceTimeoutError(MedvantaError):
    code = ErrorCode.SOURCE_TIMEOUT


class LicenseRestrictedError(MedvantaError):
    code = ErrorCode.LICENSE_RESTRICTED


class DocumentNotFoundError(MedvantaError):
    code = ErrorCode.DOCUMENT_NOT_FOUND


class InsufficientEvidenceError(MedvantaError):
    code = ErrorCode.INSUFFICIENT_EVIDENCE


class ConflictingEvidenceError(MedvantaError):
    code = ErrorCode.CONFLICTING_EVIDENCE


class UngroundedClaimError(MedvantaError):
    code = ErrorCode.UNGROUNDED_CLAIM


class PhysicianVerificationRequiredError(MedvantaError):
    code = ErrorCode.PHYSICIAN_VERIFICATION_REQUIRED


class ValidationNotAllowedError(MedvantaError):
    code = ErrorCode.VALIDATION_NOT_ALLOWED


class RateLimitedError(MedvantaError):
    code = ErrorCode.RATE_LIMITED


class NotFoundError(MedvantaError):
    code = ErrorCode.DOCUMENT_NOT_FOUND
