"""专用随机 MySQL 库验证电商同名建档和人员预览并发，不访问业务库。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from backend.core.errors import ApiError
from backend.modules.source.dto.supplier_dto import SupplierSave
from backend.modules.source.public import SourceDirectory
from backend.modules.source.service.supplier_service import SupplierService
from backend.modules.task.dto.supplier_owner_dto import OwnerChange, OwnerQuery, OwnerSave
from backend.modules.task.service.supplier_owner_service import SupplierOwnerService
from backend.tests.test_matching_mysql import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_owners import ACTOR
from backend.tests.test_supplier_owners import setup as setup


def race(operation):
    barrier = Barrier(2)

    def run(_):
        barrier.wait(timeout=10)
        try:
            operation()
            return 200
        except ApiError as error:
            return error.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        return sorted(pool.map(run, range(2)))


def test_concurrent_manual_creation_preserves_one_ecommerce_master(engine):
    service = SupplierService(engine)
    assert race(lambda: service.save(SupplierSave(name="电商并发供应商"), ACTOR)) == [200, 409]
    found = SourceDirectory(engine).suppliers("", "", 1, 20, business_line="ecommerce")
    assert found["total"] == 1


def test_concurrent_ecommerce_preview_keeps_one_history_version(setup, engine):
    _, rows = setup
    master = SupplierService(engine).save(SupplierSave(name=rows[0].supplierName), ACTOR)
    service = SupplierOwnerService(engine)
    body = OwnerChange(
        businessLine="ecommerce",
        items=[{"supplierId": master.supplierId, "companyId": rows[0].companyId, "revision": 0}],
        memberId=2,
        effectiveDate=service.options().today,
    )
    preview = service.preview(body, ACTOR)
    save = OwnerSave(**body.model_dump(), previewToken=preview.previewToken)
    assert race(lambda: service.save(save, ACTOR)) == [200, 409]
    assert len(service.history(master.supplierId, rows[0].companyId, "ecommerce").items) == 1
    assert all(row.current is None for row in service.browse(OwnerQuery()).items)
