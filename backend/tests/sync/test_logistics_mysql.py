"""专用随机 MySQL 库验证物流请求互斥；未提供专用连接时明确跳过。"""

from uuid import uuid4

from backend.app import create_events
from backend.core.config import Settings
from backend.integrations.logistics.client import LogisticsClient
from backend.modules.sync.dto.logistics_dto import LogisticsPull
from backend.modules.sync.entity.logistics_job import logistics_jobs
from backend.modules.sync.service.logistics_job_service import LogisticsJobService
from backend.tests.test_matching_mysql import engine as engine
from backend.tests.test_matching_mysql import race
from sqlalchemy import func, select


def jobs(engine):
    return LogisticsJobService(
        engine,
        LogisticsClient(
            Settings(logistics_base_url="https://logistics.example.test", logistics_api_token="x" * 32)
        ),
        create_events(),
        lambda owner: None,
    )


def test_same_request_concurrent_start_is_idempotent(engine):
    service = jobs(engine)
    body = LogisticsPull(requestId=str(uuid4()))
    assert race(lambda: service.start("admin", body), lambda: service.start("admin", body)) == ["ok", "ok"]
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(logistics_jobs)) == 1


def test_different_requests_cannot_start_overlapping_rounds(engine):
    service = jobs(engine)

    def start():
        service.start("admin", LogisticsPull(requestId=str(uuid4())))

    assert race(start, start) == [409, "ok"]
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(logistics_jobs)) == 1
