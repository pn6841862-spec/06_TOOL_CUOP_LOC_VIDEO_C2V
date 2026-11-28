"""Reusable Qt background worker thread with progress, log, and cancellation."""

from __future__ import annotations

import threading
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal


class TaskWorker(QThread):
    """Execute a blocking callable in a worker thread with signals."""

    log_signal = Signal(str)
    progress_signal = Signal(int)
    done_signal = Signal(object)
    error_signal = Signal(str)

    def __init__(self, fn: Callable[..., Any]) -> None:
        super().__init__()
        self._fn = fn
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def run(self) -> None:
        try:
            res = self._fn(
                lambda msg: self.log_signal.emit(str(msg)),
                lambda p: self.progress_signal.emit(max(0, min(100, int(round(p * 100))))),
                self.is_cancelled,
            )
            self.done_signal.emit(res)
        except InterruptedError as exc:
            self.log_signal.emit(str(exc))
            self.done_signal.emit(None)
        except Exception as exc:
            self.error_signal.emit(str(exc))

