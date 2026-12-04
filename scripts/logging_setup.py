"""Minimal key=value logging, so log lines read ``event key=value ...``."""

from __future__ import annotations

import logging
import sys

logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(levelname)s %(message)s")


class _KV:
    def __init__(self, name: str):
        self._log = logging.getLogger(name)

    def _emit(self, level: int, event: str, **kw) -> None:
        self._log.log(level, " ".join([event, *(f"{k}={v}" for k, v in kw.items())]))

    def info(self, event: str, **kw) -> None:
        self._emit(logging.INFO, event, **kw)

    def warning(self, event: str, **kw) -> None:
        self._emit(logging.WARNING, event, **kw)

    def error(self, event: str, **kw) -> None:
        self._emit(logging.ERROR, event, **kw)


def get_logger(name: str) -> _KV:
    return _KV(name)
