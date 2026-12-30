# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false
import json
import logging
from collections.abc import Iterable, Iterator
from heapq import heappop, heappush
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

type Search = tuple[float, int, int, Iterator[ValidationError]]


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
    answers: tuple[Validator, ...] = answers_of_type(body=body, answers=rules.allowed_answers)
    if any(answer.is_valid(instance=body) for answer in answers):
        return
    answer: Validator = closest_answer(body=body, answers=answers)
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


def answers_of_type(*, body: JsonValue, answers: tuple[Validator, ...]) -> tuple[Validator, ...]:
    empty: JsonValue = type(body)()
    return tuple(answer for answer in answers if not refuses_type(answer=answer, empty=empty)) or answers


def refuses_type(*, answer: Validator, empty: JsonValue) -> bool:
    return any(error.validator == "type" and not error.path for error in answer.iter_errors(instance=empty))


def closest_answer(*, body: JsonValue, answers: tuple[Validator, ...]) -> Validator:
    searches: list[Search] = [
        (0.0, 0, index, answer.iter_errors(instance=body)) for index, answer in enumerate(answers)
    ]
    while True:
        wrong_share, depth, index, errors = heappop(searches)
        error: ValidationError | None = next(errors, None)
        if not error:
            return answers[index]
        wrong_share += share_of(body=body, error=error)
        heappush(searches, (wrong_share, min(depth, -len(error.path)), index, errors))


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
        case "maxItems":
            limit: Any = error.validator_value
            return share * (len(node) - limit) / len(node)
        case "required":
            return share / (len(node) + 1)
        case _:
            return share


@log_debug
def redacted_explanation(*, body: JsonValue, json_path: str, answer: Validator) -> str:
    errors: Iterator[ValidationError] = every_error(errors=answer.iter_errors(instance=body))
    at_path: Iterator[ValidationError] = (error for error in errors if error.json_path == json_path)
    error: ValidationError | None = max(at_path, key=relevance, default=None)
    return error.message if error else "the failing value is a redacted field"


def every_error(*, errors: Iterable[ValidationError]) -> Iterator[ValidationError]:
    for error in errors:
        yield error
        yield from every_error(errors=error.context or ())
