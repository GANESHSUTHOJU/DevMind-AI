from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

from app.core.config import get_settings

_tracer_initialized = False


def setup_telemetry() -> None:
    global _tracer_initialized
    if _tracer_initialized:
        return
    settings = get_settings()
    provider = TracerProvider(resource=Resource.create({"service.name": settings.APP_NAME}))
    trace.set_tracer_provider(provider)
    _tracer_initialized = True


def get_tracer(name: str = "devmind"):
    setup_telemetry()
    return trace.get_tracer(name)


@contextmanager
def trace_span(name: str, attributes: dict | None = None) -> Iterator[trace.Span]:
    tracer = get_tracer()
    with tracer.start_as_current_span(name) as span:
        if attributes:
            for k, v in attributes.items():
                if v is not None:
                    span.set_attribute(k, str(v))
        yield span
