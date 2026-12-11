"""外贸手工建档同名并发专项；仅在已配置的专用随机 MySQL 测试库运行。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from backend.core.errors import ApiError
from backend.modules.source.dto.supplier_dto import SupplierSave
from backend.modules.source.entity import suppliers
from backend.modules.source.service.supplier_service import SupplierService
from backend.tests.test_matching_mysql import engine as engine
from sqlalchemy import func, select


def test_trade_manual_name_only_created_once(engine):
    service = SupplierService(engine)
    barrier = Barrier(2)

    def save(_):
        barrier.wait(timeout=10)
        try:
            service.save(SupplierSave(name="外贸并发同名"), "user:test", "trade")
            return 200
        except ApiError as error:
            return error.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, range(2))) == [200, 409]
    with engine.connect() as connection:
        assert (
            connection.execute(
                select(func.count())
                .select_from(suppliers)
                .where(
                    suppliers.c.business_line == "trade",
                    suppliers.c.name == "外贸并发同名",
                )
            ).scalar_one()
            == 1
        )
