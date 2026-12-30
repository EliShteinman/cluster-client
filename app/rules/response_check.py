# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
import json
import logging
from collections.abc import Iterable
from functools import partial
from itertools import islice
from typing import Any

from jsonschema.exceptions import ValidationError, best_match, relevance
from jsonschema.protocols import Validator
from pydantic import JsonValue

from app.consts import NOT_JSON_RULE, TOO_DEEP_RULE
from app.errors import NonStandardJsonError, ResponseRejectedError
from app.logger.decorators import log_debug
from app.rules.redacted_fields import without_fields
from app.rules.response_rules import ResponseRules

ROOT: str = "$"
MAX_COMPARED_ERRORS: int = 100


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
            body=without_fields(body=body, names=rules.redacted_fields),
            json_path=error.json_path,
            answer=answer,
        ),
    )


def closest_answer(*, body: JsonValue, answers: tuple[Validator, ...]) -> Validator:
    return min(answers, key=partial(wrong_share, body))


def wrong_share(body: JsonValue, answer: Validator) -> tuple[float, int]:
    errors: list[ValidationError] = list(islice(answer.iter_errors(instance=body), MAX_COMPARED_ERRORS))
    deepest: int = max(len(error.path) for error in errors)
    return sum(share_of(body=body, error=error) for error in errors), -deepest


def share_of(*, body: JsonValue, error: ValidationError) -> float:
    share: float = 1.0
    node: Any = body
    for step in error.path:
        share /= len(node)
        node = node[step]
    match error.validator:
        case "additionalProperties":
            schema: Any = error.schema
            return share * len(node.keys() - schema.get("properties", {}).keys()) / len(node)
        case "required":
            return share / (len(node) + 1)
        case _:
            return share


@log_debug
def redacted_explanation(*, body: JsonValue, json_path: str, answer: Validator) -> str:
    errors: list[ValidationError] = every_error(errors=answer.iter_errors(instance=body))
    at_path: list[ValidationError] = [error for error in errors if error.json_path == json_path]
    if not at_path:
        return "the failing value is a redacted field"
    return max(at_path, key=relevance).message


def every_error(*, errors: Iterable[ValidationError]) -> list[ValidationError]:
    return [found for error in errors for found in (error, *every_error(errors=error.context or ()))]
