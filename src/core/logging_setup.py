"""
Centralized observability setup: structlog + Sentry.

Call setup_logging() once at process startup (before any logger use).
All existing `logging.getLogger(__name__)` calls continue to work —
their output is routed through structlog processors automatically.
"""
import logging
import os
import sys
from typing import Any, Optional

import structlog


def _add_logger_name_safe(
    logger: Any, method_name: str, event_dict: dict
) -> dict:
    """Extract logger name from stdlib record or structlog logger (handles None)."""
    record = event_dict.get("_record")
    if record is not None:
        event_dict.setdefault("logger", record.name)
    elif logger is not None and hasattr(logger, "name"):
        event_dict.setdefault("logger", logger.name)
    return event_dict


def setup_logging(log_env: Optional[str] = None) -> None:
    """
    Configure structlog + stdlib bridge + optional Sentry.

    Args:
        log_env: "dev" → colored console; anything else → JSON.
                 Defaults to LOG_ENV env var, fallback "production".
    """
    if log_env is None:
        log_env = os.getenv("LOG_ENV", "production")

    use_json = log_env != "dev"
    renderer = structlog.processors.JSONRenderer() if use_json else structlog.dev.ConsoleRenderer()

    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        _add_logger_name_safe,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]

    # structlog native loggers (structlog.get_logger())
    structlog.configure(
        processors=shared_processors + [
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.ExceptionRenderer(),
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # Bridge stdlib logging → structlog processor chain
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            *shared_processors,
            renderer,
        ],
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)

    # Silence noisy third-party loggers
    for noisy in ("aiogram", "aiohttp", "asyncio", "discord"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _init_sentry()


def _init_sentry() -> None:
    sentry_dsn = os.getenv("SENTRY_DSN")
    if not sentry_dsn:
        return

    try:
        import sentry_sdk
        from sentry_sdk.integrations.logging import LoggingIntegration

        sentry_sdk.init(
            dsn=sentry_dsn,
            integrations=[
                LoggingIntegration(
                    level=logging.WARNING,
                    event_level=logging.ERROR,
                ),
            ],
            traces_sample_rate=0.1,
            environment=os.getenv("LOG_ENV", "production"),
        )
        logging.getLogger(__name__).info("Sentry initialized")
    except Exception as exc:
        logging.getLogger(__name__).warning(f"Sentry init failed: {exc}")
