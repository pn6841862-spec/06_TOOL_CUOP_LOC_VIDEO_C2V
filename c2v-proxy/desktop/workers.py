"""Background workers for long-running VPN/Docker operations."""

from __future__ import annotations

from collections import deque
from typing import Any, Callable

from PyQt5.QtCore import QObject, QThread, pyqtSignal


class WorkerThread(QThread):
    finished_ok = pyqtSignal(object)
    finished_err = pyqtSignal(str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self):
        try:
            result = self._fn(*self._args, **self._kwargs)
            self.finished_ok.emit(result)
        except Exception as e:
            self.finished_err.emit(str(e))


class TaskRunner(QObject):
    """
    Chạy task nền — có hàng đợi, không bung hết thread cùng lúc.
    Mở 50 proxy cùng lúc trước đây dễ làm Docker/app văng.
    """

    task_done = pyqtSignal(str, object)
    task_error = pyqtSignal(str, str)

    def __init__(self, parent=None, max_workers: int = 3):
        super().__init__(parent)
        self._max_workers = max(1, int(max_workers))
        self._threads: list[WorkerThread] = []
        self._queue: deque[tuple[str, Callable, tuple, dict]] = deque()

    @property
    def pending_count(self) -> int:
        return len(self._queue) + len(self._threads)

    def run(self, task_id: str, fn, *args, **kwargs):
        self._queue.append((task_id, fn, args, kwargs))
        self._pump()

    def _pump(self) -> None:
        while len(self._threads) < self._max_workers and self._queue:
            task_id, fn, args, kwargs = self._queue.popleft()
            thread = WorkerThread(fn, *args, **kwargs)

            def _ok(r, tid=task_id, th=thread):
                self._on_ok(tid, th, r)

            def _err(e, tid=task_id, th=thread):
                self._on_err(tid, th, e)

            thread.finished_ok.connect(_ok)
            thread.finished_err.connect(_err)
            self._threads.append(thread)
            thread.start()

    def _on_ok(self, task_id: str, thread: WorkerThread, result: Any):
        self._cleanup(thread)
        self.task_done.emit(task_id, result)

    def _on_err(self, task_id: str, thread: WorkerThread, error: str):
        self._cleanup(thread)
        self.task_error.emit(task_id, error)

    def _cleanup(self, thread: WorkerThread):
        if thread in self._threads:
            self._threads.remove(thread)
        try:
            thread.deleteLater()
        except Exception:
            pass
        self._pump()
