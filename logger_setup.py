"""
Logging configuration for Blessware.
Provides a SafeFormatter that doesn't crash on format errors,
and a project logger with rotating file handler.
"""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import PROJECT_DIR, BLESSWARE_DEBUG


class SafeFormatter(logging.Formatter):
    """A formatter that never raises on malformed format strings."""

    def format(self, record: logging.LogRecord) -> str:
        try:
            record.msg = record.msg % record.args if record.args else record.msg
        except TypeError:
            pass
        record.args = ""
        return super().format(record)


def setup_logger(name: str = "blessware") -> logging.Logger:
    """Create and return the project logger with rotating file handler."""
    log_path = PROJECT_DIR / "blessware.log"

    handler = RotatingFileHandler(
        str(log_path),
        mode="w",
        encoding="utf-8",
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=3,
    )
    formatter = SafeFormatter("%(asctime)s [%(levelname)s] %(message)s")
    handler.setFormatter(formatter)

    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG if BLESSWARE_DEBUG else logging.INFO)
    # Avoid duplicate handlers on re-import
    if not logger.handlers:
        logger.addHandler(handler)

    # Suppress noisy library loggers
    logging.getLogger("httpcore").setLevel(
        logging.DEBUG if BLESSWARE_DEBUG else logging.WARNING
    )
    logging.getLogger("httpx").setLevel(
        logging.DEBUG if BLESSWARE_DEBUG else logging.WARNING
    )

    if BLESSWARE_DEBUG:
        logger.info("Debug mode enabled")

    return logger


# Module-level convenience
logger = setup_logger()
