"""Traces da aplicação, exportados por OTLP/HTTP para o Collector."""

import json

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from . import config

# Única decisão sobre conteúdo no trace: só development captura pergunta, mensagens e resposta.
# Qualquer outro valor de APP_ENV é tratado como production.
ENVIRONMENT = "development" if config.APP_ENV == "development" else "production"
CAPTURE_CONTENT = ENVIRONMENT == "development"


def setup() -> None:
    resource = Resource.create({"service.name": config.OTEL_SERVICE_NAME,
                                "deployment.environment.name": ENVIRONMENT})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=f"{config.OTEL_EXPORTER_OTLP_ENDPOINT}/v1/traces")
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=1000))
    trace.set_tracer_provider(provider)


def capture(span: trace.Span, key: str, value) -> None:
    """Grava conteúdo no span apenas quando o ambiente permite."""
    if CAPTURE_CONTENT:
        span.set_attribute(key, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))


tracer = trace.get_tracer("assistant")
