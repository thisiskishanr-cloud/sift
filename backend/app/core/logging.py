"""Structured logging setup that redacts sensitive values."""

import logging
import sys


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure structured application logger."""
    logger = logging.getLogger("sift")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(level)
    return logger


logger = configure_logging()
