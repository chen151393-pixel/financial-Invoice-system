"""统一保存的并发只在专用随机 MySQL 库验证。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from backend.core.config import load_settings
from backend.core.errors import ApiError
from backend.modules.identity.dao import user_dao
from backend.modules.identity.dto.user_business_dto import UserBusinessSave
from backend.modules.identity.service.access_service import AccessService
from backend.modules.identity.service.session_service import IdentityService
from backend.modules.identity.service.user_access_preview import UserAccessPreviewService
from backend.tests.test_matching_mysql import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_owners import setup as setup


def test_concurrent_unified_edits_do_not_mix_business_and_roles(engine, env, setup):
    identity = IdentityService(load_settings(env))
    service = AccessService(engine, identity, None)
    detail = UserAccessPreviewService(engine, identity).detail(1, "user:admin")
    barrier = Barrier(2)

    def save(choice):
        role, line = choice
        barrier.wait(timeout=10)
        try:
            service.set_user_access(
                1,
                [role],
                True,
                False,
                "user:admin",
                detail.preview.version,
                UserBusinessSave(businessLines=[line], revision=detail.business.revision),
                access_lines=["trade" if line == "ecommerce" else "ecommerce"],
                access_revision=detail.accessRevision,
            )
            return 200, choice
        except ApiError as error:
            return error.status, choice

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(save, [("purchaser", "ecommerce"), ("viewer", "trade")]))
    assert sorted(code for code, _ in results) == [200, 409]
    role, line = next(value for code, value in results if code == 200)
    with engine.connect() as connection:
        user = user_dao.get(connection, 1)
        assert user["business_lines"] == [line] and user["business_revision"] == 2
        assert user_dao.roles_by_user(connection)[1] == {role}
        assert user["access_revision"] == 1
        assert user["access_lines"] == ["trade" if line == "ecommerce" else "ecommerce"]
