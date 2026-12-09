"""进程存活与数据库就绪探针；不读取业务数据、不触发后台作业。"""

from threading import Event, Lock
from time import monotonic

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError


class HealthCheck:
    def __init__(self, engine):
        self.engine = engine
        self.started = Event()
        self._lock = Lock()
        self._expires = 0.0
        self._connected = False

    def start(self):
        self._expires = 0.0
        self.started.set()

    def stop(self):
        self.started.clear()

    def ready(self):
        if not self.started.is_set() or self.engine is None:
            return False
        if monotonic() < self._expires:
            return self._connected
        # 故障时只允许一个连接检查；其他调用立即返回未就绪，避免探针挤满线程或连接池。
        # 不承诺绕过驱动/连接池超时，HTTP 监控应另外设置自己的等待上限。
        if not self._lock.acquire(blocking=False):
            return False
        try:
            if monotonic() < self._expires:
                return self._connected
            try:
                with self.engine.connect() as connection:
                    self._connected = connection.execute(text("SELECT 1")).scalar_one() == 1
            except SQLAlchemyError:
                # 不向匿名探针泄露连接地址、凭据、异常原文或表名。
                self._connected = False
            self._expires = monotonic() + (5 if self._connected else 1)
            return self._connected and self.started.is_set()
        finally:
            self._lock.release()


def create_router(health):
    router = APIRouter(prefix="/api/health", tags=["基础设施"])

    @router.get("")
    def live():
        return {"status": "ok"}

    @router.get("/ready")
    def ready():
        available = health.ready()
        return JSONResponse(
            {"status": "ready" if available else "not_ready"},
            status_code=200 if available else 503,
        )

    return router
