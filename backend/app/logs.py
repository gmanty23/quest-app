"""The backend's own log lines in the uvicorn terminal ("[quest] ..."). uvicorn only shows its own loggers, so this
one gets its own handler. LOG_LEVEL=INFO (default) shows each board step; DEBUG also prints the few-shot prompt;
WARNING silences it. Never log keys or .env contents."""
from __future__ import annotations

import logging

from . import config


def get_logger() -> logging.Logger:
    log = logging.getLogger("quest")
    if not log.handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter("%(asctime)s [quest] %(message)s", "%H:%M:%S"))
        log.addHandler(h)
        log.propagate = False
    log.setLevel(config.get_settings().log_level.upper())
    return log
