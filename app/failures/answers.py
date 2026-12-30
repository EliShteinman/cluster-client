import json
import logging

from pydantic import JsonValue

from app.consts import (
    ERROR_HEADER,
    FAILURE_LOGGER,
    STATUS_OF_FAILURE,
    TARGET_STATUS_HEADER,
    TEXT_ENCODING,
    FailureCode,
)
from app.errors import RequestFailedError
from app.failures.body import failure_body
from app.logger.decorators import log_debug
from app.models import Answer, FailureDetails, FailureRecord, TargetRequest
from app.rules.field_paths import FieldPath, without_fields
from app.rules.response_check import read_json
from app.rules.response_rules import ErrorBodyLimits, ResponseRules


@log_debug
def failed_request_answer(
    *,
    request: TargetRequest,
    failure: RequestFailedError,
    target_response: Answer | None,
    rules: ResponseRules,
) -> Answer:
    record: FailureRecord = failure_record(
        request=request,
        failure=failure,
        target_response=target_response,
        redacted_fields=rules.redacted_fields,
    )
    answer: Answer = logged_answer(
        code=failure.code,
        details=record,
        message=f"{record.error}: {record.method} {record.url} {record.reason}",
        level=logging.WARNING,
        limits=rules.error_limits,
    )
    if target_response is None:
        return answer
    target_status: dict[str, str] = {TARGET_STATUS_HEADER: str(target_response.status_code)}
    return answer.model_copy(update={"headers": {**answer.headers, **target_status}})


@log_debug
def failure_record(
    *,
    request: TargetRequest,
    failure: RequestFailedError,
    target_response: Answer | None,
    redacted_fields: tuple[FieldPath, ...],
) -> FailureRecord:
    return FailureRecord(
        error=failure.code,
        rule=failure.rule,
        field=failure.field,
        reason=failure.reason,
        method=request.method,
        url=request.url,
        target_status_code=None if target_response is None else target_response.status_code,
        target_response=None
        if target_response is None
        else redacted_content(content=target_response.content, redacted_fields=redacted_fields),
    )


@log_debug
def redacted_content(*, content: bytes, redacted_fields: tuple[FieldPath, ...]) -> str:
    text: str = content.decode(encoding=TEXT_ENCODING, errors="replace")
    try:
        body: JsonValue = read_json(content=text)
        redacted: JsonValue = without_fields(body=body, field_paths=redacted_fields)
        return text if redacted == body else json.dumps(obj=redacted, ensure_ascii=False)
    except ValueError, RecursionError:
        return text


@log_debug
def logged_answer(
    *, code: FailureCode, details: FailureDetails, message: str, level: int, limits: ErrorBodyLimits
) -> Answer:
    logging.getLogger(name=FAILURE_LOGGER).log(
        level=level, msg=message, extra=details.model_dump(mode="json")
    )
    return Answer(
        status_code=STATUS_OF_FAILURE[code],
        headers={"content-type": "application/json", ERROR_HEADER: code},
        content=failure_body(details=details, limits=limits)
        .model_dump_json(exclude_none=True)
        .encode(encoding=TEXT_ENCODING),
    )
