"""隔离 MySQL 验证同名建号与同版本重置密码只成功一次。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from backend.core.config import load_settings
from backend.core.errors import ApiError
from backend.modules.identity.dto.local_account_dto import CreateLocalAccount, ResetLocalPassword
from backend.modules.identity.service.access_reader import AccessReader
from backend.modules.identity.service.session_service import IdentityService
from backend.tests.test_matching_mysql import engine as engine


def run_pair(operation):
    barrier = Barrier(2)

    def attempt(_):
        barrier.wait(timeout=10)
        try:
            return operation()
        except ApiError as error:
            assert error.status == 409
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(attempt, range(2)))
    assert result.count(None) == 1
    return next(value for value in result if value is not None)


def test_concurrent_local_account_lifecycle(engine, env):
    service = IdentityService(load_settings(env), AccessReader(engine)).local_accounts
    initial = "mysql-local-fixture-001"
    body = CreateLocalAccount(
        username="test.purchaser",
        name="并发测试",
        role="purchaser",
        accessLines=["trade"],
        password=initial,
        confirmation=initial,
    )
    first = run_pair(lambda: service.create(body, "user:admin"))
    password = "mysql-local-fixture-002"
    reset = ResetLocalPassword(revision=1, password=password, confirmation=password)
    second = run_pair(lambda: service.reset(first.id, reset, "user:admin"))
    assert second == first
    actor, revision = service.authenticate(second.username, password, None, None)
    assert actor.startswith("user:local:") and revision == 2
