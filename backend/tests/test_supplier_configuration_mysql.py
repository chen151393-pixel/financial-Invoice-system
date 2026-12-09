"""统一配置并发专项：同一预览只能提交一次，使用专用随机 MySQL 库。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from backend.core.errors import ApiError
from backend.modules.task.dao import (
    supplier_company_config_dao,
    supplier_group_dao,
    supplier_owner_dao,
    supplier_setting_dao,
)
from backend.modules.task.dto.supplier_configuration_dto import ConfigurationSave
from backend.tests.task.test_supplier_company_config import body as company_body
from backend.tests.test_matching_mysql import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_configuration import body_for
from backend.tests.test_supplier_configuration import unified as unified
from backend.tests.test_supplier_owners import ACTOR
from backend.tests.test_supplier_owners import setup as setup


def test_same_unified_preview_only_commits_once(engine, unified):
    service, rows, _ = unified
    body = body_for(rows)
    preview = service.preview(body, ACTOR)
    saved = ConfigurationSave(**body.model_dump(), previewToken=preview.previewToken)
    barrier = Barrier(2)

    def save(_):
        barrier.wait(timeout=10)
        try:
            service.save(saved, ACTOR)
            return 200
        except ApiError as error:
            return error.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, range(2))) == [200, 409]
    with engine.connect() as connection:
        assert supplier_setting_dao.get(connection, body.supplierId)["version"] == 1
        assert supplier_group_dao.by_supplier(connection, body.supplierId)["version"] == 1
        assert len(supplier_owner_dao.records(connection)) == 2


def test_same_company_preview_only_commits_once(engine, unified):
    service, rows, _ = unified
    body = company_body(service, rows[0])
    token = service.preview(body, ACTOR).previewToken
    request = ConfigurationSave(**body.model_dump(), previewToken=token)
    barrier = Barrier(2)

    def save(_):
        barrier.wait(timeout=10)
        try:
            service.save(request, ACTOR)
            return 200
        except ApiError as error:
            return error.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, range(2))) == [200, 409]
    with engine.connect() as connection:
        assert (
            supplier_company_config_dao.get(connection, rows[0].supplierId, rows[0].companyId)["version"] == 1
        )
        assert supplier_group_dao.by_supplier(connection, rows[0].supplierId) is None
