from typing import Annotated

from pydantic import AfterValidator, AnyHttpUrl, Field, TypeAdapter

HTTP_URL: TypeAdapter[AnyHttpUrl] = TypeAdapter(type=AnyHttpUrl)
BASE_URL_PATTERN: str = r"^[^?#]*[^/?#]$"


def checked_http_url(url: str) -> str:
    HTTP_URL.validate_python(url)
    return url


type HttpUrlText = Annotated[str, AfterValidator(func=checked_http_url)]
type BaseUrlText = Annotated[HttpUrlText, Field(pattern=BASE_URL_PATTERN)]
