from copy import deepcopy
from pathlib import Path
from typing import Annotated

from pydantic import Field, JsonValue, TypeAdapter, ValidationError

from app.errors import RuntimeFileError
from app.logger.decorators import log_debug, log_info

ALL_ITEMS: str = "[*]"
FIELD_PATH_PATTERN: str = r"^\$(\.[^.\[\]]+|\[\*\])*\.[^.\[\]]+$"

type FieldPath = tuple[str, ...]
type FieldPathText = Annotated[str, Field(pattern=FIELD_PATH_PATTERN)]

FIELD_PATH_LIST: TypeAdapter[list[FieldPathText]] = TypeAdapter(type=list[FieldPathText])


@log_info(inputs=("path",))
@log_debug
def load_field_paths(*, path: Path) -> tuple[FieldPath, ...]:
    try:
        texts: list[str] = FIELD_PATH_LIST.validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise RuntimeFileError(path=path, reason=str(object=error)) from error
    return tuple(steps_of(text=text) for text in texts)


def steps_of(*, text: str) -> FieldPath:
    _root: str
    steps: list[str]
    _root, *steps = text.replace(ALL_ITEMS, f".{ALL_ITEMS}").split(sep=".")
    return tuple(steps)


@log_debug
def without_fields(*, body: JsonValue, field_paths: tuple[FieldPath, ...]) -> JsonValue:
    cleaned: JsonValue = deepcopy(x=body)
    for field_path in field_paths:
        delete_field(node=cleaned, field_path=field_path)
    return cleaned


def delete_field(*, node: JsonValue, field_path: FieldPath) -> None:
    step: str = field_path[0]
    rest: FieldPath = field_path[1:]
    match node:
        case list() if step == ALL_ITEMS:
            for item in node:
                delete_field(node=item, field_path=rest)
        case dict() if step in node and rest:
            delete_field(node=node[step], field_path=rest)
        case dict() if step in node:
            del node[step]
        case _:
            pass
