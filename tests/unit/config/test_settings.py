import pytest
from pydantic import ValidationError

from app.config.settings import ForwardingSettings, TelemetrySettings


@pytest.mark.parametrize("connect_timeout_seconds", [28.0, 30.0], ids=["equal", "longer"])
def test_a_connect_timeout_not_shorter_than_the_total_is_refused(connect_timeout_seconds: float) -> None:
    with pytest.raises(ValidationError):
        ForwardingSettings(connect_timeout_seconds=connect_timeout_seconds, timeout_seconds=28.0)


@pytest.mark.parametrize(
    "url",
    ["collector", "ftp://collector", "http://collector:99999", "http:collector:4318", "http://a/"],
)
def test_an_otlp_endpoint_the_exporter_cannot_use_is_refused(url: str) -> None:
    with pytest.raises(ValidationError):
        TelemetrySettings(otlp_endpoint=url)
