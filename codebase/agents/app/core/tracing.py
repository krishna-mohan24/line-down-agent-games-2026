"""Optional OpenTelemetry → Cloud Trace export (ENABLE_TRACING=true).

ADK already creates OpenTelemetry spans for agent runs, model calls and tool calls; it only needs a tracer provider
with an exporter. Tracing stays off by default so local runs need no Google Cloud credentials for it.
"""

from __future__ import annotations

import logging

from app.core.logging import log_event


def setup_tracing(project_id: str) -> None:
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider = TracerProvider(resource=Resource.create({"service.name": "ag-agents"}))
        provider.add_span_processor(BatchSpanProcessor(CloudTraceSpanExporter(project_id=project_id or None)))
        trace.set_tracer_provider(provider)
        log_event("tracing_enabled", exporter="cloud_trace")
    except Exception as exc:  # tracing must never take the service down
        log_event("tracing_setup_failed", level=logging.WARNING, error=str(exc))
