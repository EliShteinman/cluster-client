# pyright: reportUnknownMemberType=false
from pathlib import Path

from app.consts import NOT_JSON_RULE, TOO_DEEP_RULE, FailureCode
from app.errors import RuntimeFileError
from app.failures.body import failure_body
from app.logger.decorators import log_debug, log_info
from app.models import FailureBody, FailureDetails
from app.rules.response_rules import ErrorBodyLimits, ResponseRules


@log_info()
@log_debug
def check_own_answers(*, rules: ResponseRules, schema_path: Path) -> None:
    largest: FailureBody = largest_error_body(rules=rules)
    if not rules.schema_validator.is_valid(instance=largest.model_dump(mode="json")):
        raise RuntimeFileError(path=schema_path, reason="the schema blocks this service's largest error body")


@log_debug
def largest_error_body(*, rules: ResponseRules) -> FailureBody:
    limits: ErrorBodyLimits = rules.error_limits
    rule_names: list[str] = [NOT_JSON_RULE, TOO_DEEP_RULE, *type(rules.schema_validator).VALIDATORS]
    sendable: int = limits.part_length * limits.max_parts
    return failure_body(
        details=FailureDetails(
            error=max(FailureCode, key=len),
            rule=max(rule_names, key=len),
            field="$." + "a" * limits.field_length,
            reason="x" * (sendable + 1),
        ),
        limits=limits,
    )
