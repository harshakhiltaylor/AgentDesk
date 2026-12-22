"""
telemetry.py
------------
OpenTelemetry setup: one tracer provider, exported over OTLP.

Set OTEL_EXPORTER_OTLP_ENDPOINT to send traces to any OTLP backend. The local
default is Phoenix (see docker-compose.yml): http://localhost:6006
Without it, spans are created but not sent anywhere.

Nothing is exported until configure_exporters() is called, so tests stay offline.
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

# The OTEL_* settings are read when the provider is created, just below
load_dotenv(Path(__file__).parent.parent / ".env")

# Full prompts and tool data contain customer details, so exporting them is opt-in.
CAPTURE_CONTENT_ENV = "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"

provider = TracerProvider(resource=Resource.create(
    {"service.name": os.getenv("OTEL_SERVICE_NAME", "agentdesk")}))
otel_tracer = provider.get_tracer("agentdesk")

_configured = False


def capture_content() -> bool:
    return os.getenv(CAPTURE_CONTENT_ENV, "").lower() == "true"


def export_endpoint() -> str | None:
    """Where traces are sent, or None when export is off."""
    return (os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
            or os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") or None)


def configure_exporters() -> str | None:
    """Start exporting. Call once at application start-up. Returns the endpoint."""
    global _configured
    endpoint = export_endpoint()
    if not _configured:
        _configured = True
        trace.set_tracer_provider(provider)
        if endpoint:
            # The exporter reads the standard OTEL_EXPORTER_OTLP_* variables itself
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    return endpoint
