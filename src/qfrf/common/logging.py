from __future__ import annotations

import logging
import uuid
from datetime import datetime


class _RunIdFilter(logging.Filter):
    def __init__(self, run_id: str) -> None:
        super().__init__()
        self.run_id = run_id

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = self.run_id
        return True


def init_logger(name: str = "qfrf", level: str = "INFO", run_id: str | None = None) -> logging.Logger:
    """Initialize a console logger with a stable run_id for the current process."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    run_id = run_id or f"{datetime.utcnow():%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"

    handler = logging.StreamHandler()
    handler.setLevel(logger.level)
    handler.addFilter(_RunIdFilter(run_id=run_id))
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | run_id=%(run_id)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )

    logger.addHandler(handler)
    logger.propagate = False
    return logger

