# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
import json
import logging
from collections.abc import Iterable
from functools import partial

from jsonschema.exceptions import ValidationError, best_match, relevance
from jsonschema.protocols import Validator
from pydantic import JsonValue

from app.consts import NOT_JSON_RULE, TOO_DEEP_RULE
from app.errors import NonStandardJsonError, ResponseRejectedError
from app.logger.decorators import log_debug
from app.rules.field_paths import without_fields
from app.rules.response_rules import ResponseRules

ROOT: str = "$"


@log_debug
def check_response(*, content: bytes, rules: ResponseRules) -> None:
    if not content:
        return
    try:
        check_body(body=required_json(content=content), rules=rules)
    except RecursionError as error:
        raise ResponseRejectedError(
            rule=TOO_DEEP_RULE, field=ROOT, reason="the response body is nested too deeply to be checked"
        ) from error


@log_debug
def required_json(*, content: bytes) -> JsonValue:
    try:
        return read_json(content=content)
    except ValueError as error:
        raise ResponseRejectedError(
            rule=NOT_JSON_RULE, field=ROOT, reason=f"the response body is not JSON: {error}"
        ) from error


@log_debug
def read_json(*, content: bytes | str) -> JsonValue:
    return json.loads(s=content, parse_constant=refuse_constant)


@log_debug
def refuse_constant(constant: str) -> JsonValue:
    raise NonStandardJsonError(constant=constant)


@log_debug
def check_body(*, body: JsonValue, rules: ResponseRules) -> None:
    if any(answer.is_valid(instance=body) for answer in rules.allowed_answers):
        return
    answer: Validator = closest_answer(body=body, answers=rules.allowed_answers)
    error: ValidationError = best_match(errors=answer.iter_errors(instance=body))
    logging.getLogger(name=__name__).debug(msg=f"{error.json_path} breaks the schema: {error.message}")
    raise ResponseRejectedError(
        rule=str(object=error.validator),
        field=error.json_path,
        reason=redacted_explanation(
            body=without_fields(body=body, field_paths=rules.redacted_fields),
            json_path=error.json_path,
            answer=answer,
        ),
    )


@log_debug
def closest_answer(*, body: JsonValue, answers: tuple[Validator, ...]) -> Validator:
    return min(answers, key=partial(distance, body))


def distance(body: JsonValue, answer: Validator) -> tuple[bool, int]:
    is_other_type: bool = False
    text_length: int = 0
    for error in answer.iter_errors(instance=body):
        is_other_type |= error.validator == "type" and not error.path
        text_length += len(error.message)
    return is_other_type, text_length


@log_debug
def redacted_explanation(*, body: JsonValue, json_path: str, answer: Validator) -> str:
    errors: list[ValidationError] = every_error(errors=answer.iter_errors(instance=body))
    at_path: list[ValidationError] = [error for error in errors if error.json_path == json_path]
    if not at_path:
        return "the failing value is a redacted field"
    return max(at_path, key=relevance).message


def every_error(*, errors: Iterable[ValidationError]) -> list[ValidationError]:
    return [found for error in errors for found in (error, *every_error(errors=error.context or ()))]
