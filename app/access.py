import base64
import secrets

from app.config.settings import AccessSettings
from app.consts import ACCESS_SCHEME, TEXT_ENCODING
from app.errors import AccessDeniedError


def check_access(*, header_value: str, settings: AccessSettings) -> None:
    scheme: str
    credentials: str
    scheme, _, credentials = header_value.partition(" ")
    received: bytes = credentials.encode(encoding=TEXT_ENCODING)
    same_scheme: bool = scheme.lower() == ACCESS_SCHEME.lower()
    if not (same_scheme and secrets.compare_digest(received, expected_credentials(settings=settings))):
        raise AccessDeniedError


def expected_credentials(*, settings: AccessSettings) -> bytes:
    pair: bytes = f"{settings.username}:{settings.password.get_secret_value()}".encode(encoding=TEXT_ENCODING)
    return base64.b64encode(s=pair)
