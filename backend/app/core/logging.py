"""
ATLAS Backend — Structured Logging
Uses structlog for JSON-formatted logging with graceful fallback to standard library logging.
"""
from __future__ import annotations

import logging
import sys
from typing import Any

try:
    import structlog
    from structlog.types import Processor
    STRUCTLOG_AVAILABLE = True
except ImportError:
    STRUCTLOG_AVAILABLE = False


def add_app_context(logger: Any, method: str, event_dict: Any) -> Any:
    """Inject ATLAS application context into every log entry."""
    if isinstance(event_dict, dict):
        event_dict["app"] = "atlas"
    return event_dict


def setup_logging(log_level: str = "INFO", environment: str = "development") -> None:
    """
    Configure logging for ATLAS.
    """
    if STRUCTLOG_AVAILABLE:
        logging.basicConfig(
            format="%(message)s",
            stream=sys.stdout,
            level=logging.getLevelName(log_level.upper()),
        )
        shared_processors: list[Processor] = [
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            add_app_context,
        ]

        if environment == "production":
            processors = shared_processors + [
                structlog.processors.dict_tracebacks,
                structlog.processors.JSONRenderer(),
            ]
        else:
            processors = shared_processors + [
                structlog.dev.ConsoleRenderer(colors=True),
            ]

        structlog.configure(
            processors=processors,
            wrapper_class=structlog.make_filtering_bound_logger(
                logging.getLevelName(log_level.upper())
            ),
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            cache_logger_on_first_use=True,
        )
    else:
        logging.basicConfig(
            level=logging.getLevelName(log_level.upper()),
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            stream=sys.stdout,
        )

    # Silence noisy third-party loggers
    for noisy in ("uvicorn.access", "sqlalchemy.engine"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


class StandardLoggerAdapter:
    """Simple adapter so logger.info("event", key=val) works without structlog."""
    def __init__(self, logger: logging.Logger):
        self._logger = logger

    def info(self, event: str, **kwargs):
        msg = f"{event} | {kwargs}" if kwargs else event
        self._logger.info(msg)

    def warning(self, event: str, **kwargs):
        msg = f"{event} | {kwargs}" if kwargs else event
        self._logger.warning(msg)

    def error(self, event: str, **kwargs):
        msg = f"{event} | {kwargs}" if kwargs else event
        self._logger.error(msg)

    def debug(self, event: str, **kwargs):
        msg = f"{event} | {kwargs}" if kwargs else event
        self._logger.debug(msg)


def get_logger(name: str):
    """Get a structured or adapted standard logger."""
    if STRUCTLOG_AVAILABLE:
        return structlog.get_logger(name)
    return StandardLoggerAdapter(logging.getLogger(name))
