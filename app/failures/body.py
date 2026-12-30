from app.logger.decorators import log_debug
from app.models import FailureBody, FailureDetails
from app.rules.response_rules import ErrorBodyLimits

CUT_FIELD_PREFIX: str = "..."


@log_debug
def failure_body(*, details: FailureDetails, limits: ErrorBodyLimits) -> FailureBody:
    return FailureBody(
        error=details.error,
        rule=details.rule,
        field=shortened_field(field=details.field, max_length=limits.field_length),
        reason=reason_parts(text=details.reason, limits=limits),
    )


@log_debug
def reason_parts(*, text: str, limits: ErrorBodyLimits) -> list[str]:
    length: int = limits.part_length
    parts: list[str] = [text[start : start + length] for start in range(0, len(text), length)]
    if len(parts) <= limits.max_parts:
        return parts
    kept: list[str] = parts[: limits.max_parts - 1]
    unsent: int = len(text) - length * len(kept)
    return [*kept, f"{unsent} more characters were not sent"]


@log_debug
def shortened_field(*, field: str | None, max_length: int) -> str | None:
    if field is None or len(field) <= max_length:
        return field
    return CUT_FIELD_PREFIX + field[len(field) - max_length + len(CUT_FIELD_PREFIX) :]
