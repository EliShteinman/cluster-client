from pathlib import Path
from typing import Annotated

from pydantic import Field, JsonValue, TypeAdapter, ValidationError

from app.errors import RuntimeFileError
from app.logger.decorators import log_debug, log_info

type FieldNames = frozenset[str]

FIELD_NAME_LIST: TypeAdapter[list[str]] = TypeAdapter(type=list[Annotated[str, Field(pattern=r"^[\w-]+$")]])


@log_info(inputs=("path",))
@log_debug
def load_field_names(*, path: Path) -> FieldNames:
    try:
        return frozenset(FIELD_NAME_LIST.validate_json(path.read_bytes(), strict=True))
    except (OSError, ValidationError) as error:
        raise RuntimeFileError(path=path, reason=str(object=error)) from error


def without_fields(*, body: JsonValue, names: FieldNames) -> JsonValue:
    match body:
        case dict():
            return {
                name: without_fields(body=value, names=names)
                for name, value in body.items()
                if name not in names
            }
        case list():
            return [without_fields(body=item, names=names) for item in body]
        case _:
            return body
