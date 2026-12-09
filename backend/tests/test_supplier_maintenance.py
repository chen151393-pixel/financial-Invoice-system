"""供应商页面精简后：主列表提供完整批量范围，退役导入接口不能继续写入。"""

import pytest
from backend.app import create_app
from backend.modules.source.public import SourceDirectory
from backend.modules.task.dto.supplier_group_dto import SupplierProfileQuery
from backend.modules.task.dto.supplier_owner_dto import OwnerChange, OwnerSave
from backend.modules.task.service.supplier_profile_service import SupplierProfileService
from backend.tests.test_supplier_owners import ACTOR
from backend.tests.test_supplier_owners import engine as engine
from backend.tests.test_supplier_owners import ns as ns
from backend.tests.test_supplier_owners import setup as setup
from backend.tests.test_supplier_profiles import Wecom
from fastapi.testclient import TestClient


def test_profile_rows_supply_all_titles_and_versions_for_atomic_batch(setup, engine):
    owners, rows = setup
    profiles = SupplierProfileService(engine, SourceDirectory(engine))
    listing = profiles.browse(SupplierProfileQuery(), ACTOR)
    pairs = [item for supplier in listing.items for item in supplier.owners]
    assert {(item.supplierId, item.companyId) for item in pairs} == {
        (item.supplierId, item.companyId) for item in rows
    }
    assert len(pairs) == 2
    change = OwnerChange(
        items=[item.model_dump(include={"supplierId", "companyId", "revision"}) for item in pairs],
        memberId=2,
        effectiveDate=owners.options().today,
        reason="主列表批量更换",
    )
    preview = owners.preview(change, ACTOR)
    saved = owners.save(OwnerSave(**change.model_dump(), previewToken=preview.previewToken), ACTOR)
    assert saved.saved == 2
    assert saved.transferredTasks == 0
    current = profiles.browse(SupplierProfileQuery(), ACTOR)
    assert all(item.current.memberId == "2" for supplier in current.items for item in supplier.owners)


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/api/tasks/external-groups/import/preview"),
        ("POST", "/api/tasks/external-groups/import/confirm"),
        ("POST", "/api/tasks/external-groups/query"),
        ("POST", "/api/tasks/external-groups/associate"),
        ("GET", "/api/tasks/supplier-groups/profiles/invoicing-speed"),
        ("GET", "/api/task/supplier-groups/profiles/invoicing-speed"),
    ],
)
def test_retired_import_and_speed_routes_are_not_registered(engine, context, method, path):
    app = create_app(context.settings, context.ns, engine, wecom=Wecom())
    assert all(
        not getattr(route, "path", "").startswith("/api/tasks/external-groups") for route in app.routes
    )
    client = TestClient(app)
    response = client.request(method, path, json={} if method == "POST" else None)
    assert response.status_code in (404, 405)
