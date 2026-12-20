"""Structured JSON logging to stdout, in the shape Cloud Logging understands.

Every record is one JSON line with `severity` and `message`. Extra fields passed with `log_event(...)` are added at the
top level (Cloud Logging puts them in `jsonPayload`), e.g. one record per model call and per tool call:

    log_event("tool_call", tool="graph_trace_exposure", latency_ms=84, verdict="exposed")
    log_event("model_call", agent="blast_radius", model="gemini-3.5-flash", latency_ms=910, input_tokens=812, ...)
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

_RESERVED = set(vars(logging.makeLogRecord({})).keys()) | {"message", "asctime"}

logger = logging.getLogger("agents")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "severity": record.levelname if record.levelname != "WARN" else "WARNING",
            "message": record.getMessage(),
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "logger": record.name,
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """Readable one-line format for local runs (LOG_FORMAT=text); extra fields are appended as key=value."""

    def format(self, record: logging.LogRecord) -> str:
        extras = " ".join(
            f"{k}={v}" for k, v in record.__dict__.items() if k not in _RESERVED and not k.startswith("_")
        )
        stamp = datetime.fromtimestamp(record.created).strftime("%H:%M:%S")
        line = f"{stamp} {record.levelname:<7} {record.getMessage()}"
        if extras:
            line += f"  {extras}"
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


def configure_logging(level: str = "INFO", fmt: str = "json") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(TextFormatter() if fmt == "text" else JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    # Uvicorn installs its own handlers; route them through ours.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers[:] = []
        lg.propagate = True


def log_event(message: str, level: int = logging.INFO, **fields: Any) -> None:
    """Log one structured record. Never pass secrets or personal data as fields."""
    safe = {k if k not in _RESERVED else f"f_{k}": v for k, v in fields.items()}
    logger.log(level, message, extra=safe)
