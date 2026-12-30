from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.logging import (  # pyright: ignore[reportMissingTypeStubs]
    LoggingInstrumentor,
)
from opentelemetry.instrumentation.propagators import (
    TraceResponsePropagator,
    set_global_response_propagator,  # pyright: ignore[reportUnknownVariableType]
)
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.config.settings import TelemetrySettings
from app.consts import DISTRIBUTION_NAME, OTLP_TRACES_PATH
from app.logger.decorators import log_debug


@log_debug
def build_tracer_provider(*, settings: TelemetrySettings) -> TracerProvider:
    provider: TracerProvider = TracerProvider(
        resource=Resource.create(attributes={SERVICE_NAME: DISTRIBUTION_NAME})
    )
    if settings.export_enabled:
        exporter: OTLPSpanExporter = OTLPSpanExporter(endpoint=settings.otlp_endpoint + OTLP_TRACES_PATH)
        provider.add_span_processor(span_processor=BatchSpanProcessor(span_exporter=exporter))
    return provider


@log_debug
def start_telemetry(*, provider: TracerProvider) -> None:
    LoggingInstrumentor().instrument(
        tracer_provider=provider, inject_trace_context=True, enable_log_auto_instrumentation=False
    )
    set_global_response_propagator(propagator=TraceResponsePropagator())
    RequestsInstrumentor().instrument(tracer_provider=provider)


@log_debug
def stop_telemetry(*, provider: TracerProvider) -> None:
    RequestsInstrumentor().uninstrument()
    LoggingInstrumentor().uninstrument()
    provider.shutdown()
