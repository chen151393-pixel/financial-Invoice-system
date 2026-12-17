"""请求范围内的数据库驱动执行指标，仅收集次数和耗时。"""

from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock
from time import monotonic

from sqlalchemy import event
from sqlalchemy.engine import Engine

_active = ContextVar("query_metrics", default=None)


class QueryMetrics:
    def __init__(self):
        self._lock = Lock()
        self._count = 0
        self._total_ms = 0.0
        self._max_ms = 0.0

    def record(self, duration_ms):
        with self._lock:
            self._count += 1
            self._total_ms += duration_ms
            self._max_ms = max(self._max_ms, duration_ms)

    def snapshot(self):
        with self._lock:
            return self._count, self._total_ms, self._max_ms


@contextmanager
def measure_queries():
    metrics = QueryMetrics()
    token = _active.set(metrics)
    try:
        yield metrics
    finally:
        _active.reset(token)


def _before_execute(_conn, _cursor, _statement, _parameters, context, _executemany):
    metrics = _active.get()
    if metrics is not None:
        context.request_query_sample = (metrics, monotonic())


def _finish(context):
    sample = getattr(context, "request_query_sample", None)
    if sample is not None:
        context.request_query_sample = None
        metrics, started = sample
        metrics.record((monotonic() - started) * 1000)


def _after_execute(_conn, _cursor, _statement, _parameters, context, _executemany):
    _finish(context)


def _on_error(error):
    _finish(error.execution_context)


def install_query_metrics(engine):
    if not isinstance(engine, Engine) or event.contains(engine, "before_cursor_execute", _before_execute):
        return
    event.listen(engine, "before_cursor_execute", _before_execute)
    event.listen(engine, "after_cursor_execute", _after_execute)
    event.listen(engine, "handle_error", _on_error)
