"""Allowlisted attributes. No queries, evidence, identities or exception messages."""

import os
from contextlib import contextmanager
from functools import lru_cache

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import StatusCode


@lru_cache(maxsize=1)
def tracer():
    provider = TracerProvider(resource=Resource.create({"service.name": "tracepilot-qa"}))
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    return provider.get_tracer("tracepilot")


@contextmanager
def stage(name: str):
    with tracer().start_as_current_span(
        name, record_exception=False, set_status_on_exception=False
    ) as span:
        try:
            yield span
        except Exception:
            span.set_status(StatusCode.ERROR)
            raise


def trace_id(span):
    return trace.format_trace_id(span.get_span_context().trace_id)
