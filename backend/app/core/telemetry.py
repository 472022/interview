"""OpenTelemetry initialization (no-op when otel packages aren't installed)."""
from __future__ import annotations

from app.core.config import get_settings

_initialized = False


def init_tracing() -> None:
    """Idempotent OTel setup. Skips silently if otel deps aren't installed."""
    global _initialized
    if _initialized:
        return
    settings = get_settings()
    try:
        from opentelemetry import trace  # noqa: PLC0415
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor  # noqa: PLC0415
        from opentelemetry.sdk.resources import SERVICE_NAME, Resource  # noqa: PLC0415
        from opentelemetry.sdk.trace import TracerProvider  # noqa: PLC0415
    except ImportError:
        _initialized = True
        return

    resource = Resource.create({SERVICE_NAME: settings.otel_service_name})
    provider = TracerProvider(resource=resource)
    if settings.otel_exporter_otlp_endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (  # noqa: PLC0415
                OTLPSpanExporter,
            )
            from opentelemetry.sdk.trace.export import BatchSpanProcessor  # noqa: PLC0415

            provider.add_span_processor(
                BatchSpanProcessor(
                    OTLPSpanExporter(
                        endpoint=settings.otel_exporter_otlp_endpoint, insecure=True
                    )
                )
            )
        except ImportError:
            pass
    trace.set_tracer_provider(provider)
    HTTPXClientInstrumentor().instrument()
    _initialized = True
