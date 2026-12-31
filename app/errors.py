from pathlib import Path
from typing import ClassVar

from app.consts import ACCESS_HEADER, FailureCode


class ClusterClientError(Exception):
    pass


class RuntimeFileError(ClusterClientError):
    def __init__(self, *, path: Path, reason: str) -> None:
        super().__init__(f"cannot use {path}: {reason}")


class NonStandardJsonError(ClusterClientError, ValueError):
    def __init__(self, *, constant: str) -> None:
        super().__init__(f"{constant} is not a JSON value")


class AccessDeniedError(ClusterClientError):
    def __init__(self) -> None:
        super().__init__(f"the {ACCESS_HEADER} header is missing or does not hold the expected credentials")


class RequestFailedError(ClusterClientError):
    code: ClassVar[FailureCode]

    def __init__(self, *, reason: str, field: str | None = None, rule: str | None = None) -> None:
        super().__init__(reason)
        self.reason: str = reason
        self.field: str | None = field
        self.rule: str | None = rule


class InvalidTargetRequestError(RequestFailedError):
    code: ClassVar[FailureCode] = FailureCode.INVALID_REQUEST


class ConnectionFailedError(RequestFailedError):
    code: ClassVar[FailureCode] = FailureCode.CONNECTION_FAILED


class NoResponseError(RequestFailedError):
    code: ClassVar[FailureCode] = FailureCode.TIMEOUT


class ResponseRejectedError(RequestFailedError):
    code: ClassVar[FailureCode] = FailureCode.RESPONSE_REJECTED
