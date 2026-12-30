import json
import logging
import traceback
from datetime import UTC, datetime
from operator import is_not_none

from pydantic import BaseModel

from app.config.logging import LogFormat
from app.consts import TEXT_ENCODING

LINE_PATTERN: str = "%(asctime)s | %(levelname)-8s | %(name)s | trace_id=%(otelTraceID)s | %(message)s"
DATE_FORMAT: str = "%Y-%m-%dT%H:%M:%S%z"
NO_TRACE: str = "0"
MISSING_TRACE_PLACEHOLDER: str = "-"
TRACE_ID_FIELD: str = "otelTraceID"
SPAN_ID_FIELD: str = "otelSpanID"
STANDARD_RECORD_FIELDS: frozenset[str] = frozenset(vars(logging.makeLogRecord(dict={}))) | {
    "message",
    "asctime",
    TRACE_ID_FIELD,
    SPAN_ID_FIELD,
    "otelTraceSampled",
    "otelServiceName",
}


class LogLine(BaseModel):
    timestamp: str
    level: str
    logger: str
    message: str
    trace_id: str | None
    span_id: str | None
    extra: dict[str, object] | None
    exception: str | None


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        filled: dict[str, object] = {
            name: value for name, value in log_line_of(record=record) if is_not_none(value)
        }
        return writable(text=json.dumps(obj=filled, ensure_ascii=False, default=str))


def log_line_of(*, record: logging.LogRecord) -> LogLine:
    return LogLine(
        timestamp=datetime.fromtimestamp(timestamp=record.created, tz=UTC).isoformat(timespec="milliseconds"),
        level=record.levelname,
        logger=record.name,
        message=record.getMessage(),
        trace_id=trace_value(record=record, source=TRACE_ID_FIELD),
        span_id=trace_value(record=record, source=SPAN_ID_FIELD),
        extra=extra_fields_of(record=record) or None,
        exception="".join(traceback.format_exception(*record.exc_info)) if record.exc_info else None,
    )


def trace_value(*, record: logging.LogRecord, source: str) -> str | None:
    value: str = getattr(record, source, NO_TRACE)
    return value if value != NO_TRACE else None


def extra_fields_of(*, record: logging.LogRecord) -> dict[str, object]:
    return {name: value for name, value in vars(record).items() if name not in STANDARD_RECORD_FIELDS}


class LineFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return writable(text=super().format(record=with_trace_placeholders(record=record)))


def with_trace_placeholders(*, record: logging.LogRecord) -> logging.LogRecord:
    shown: logging.LogRecord = logging.makeLogRecord(dict=vars(record))
    for source in (TRACE_ID_FIELD, SPAN_ID_FIELD):
        if not trace_value(record=shown, source=source):
            setattr(shown, source, MISSING_TRACE_PLACEHOLDER)
    return shown


def writable(*, text: str) -> str:
    return text.encode(encoding=TEXT_ENCODING, errors="backslashreplace").decode(encoding=TEXT_ENCODING)


def build_formatter(*, log_format: LogFormat) -> logging.Formatter:
    if log_format is LogFormat.JSON:
        return JsonFormatter()
    return LineFormatter(fmt=LINE_PATTERN, datefmt=DATE_FORMAT)
