"""同名供应商与同一抬头在电商、外贸分别建档、分工和配置；全部使用隔离数据。"""

import pytest
from alembic import command
from backend.app import create_app
from backend.core.database import make_engine
from backend.core.errors import ApiError
from backend.manage import SCHEMA_INI, _config
from backend.modules.source.dto.supplier_dto import SupplierSave
from backend.modules.source.entity import suppliers
from backend.modules.source.public import SourceDirectory
from backend.modules.source.service.supplier_service import SupplierService
from backend.modules.task.dto.supplier_group_dto import (
    GroupQuery,
    GroupSave,
    SupplierNotifySave,
    SupplierProfileQuery,
)
from backend.modules.task.dto.supplier_owner_dto import OwnerChange, OwnerQuery, OwnerSave
from backend.modules.task.service.supplier_group_service import SupplierGroupService
from backend.modules.task.service.supplier_profile_service import SupplierProfileService
from backend.tests.test_source_storage import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_owners import ACTOR, change, persist
from backend.tests.test_supplier_owners import setup as setup
from backend.tests.test_supplier_profiles import Wecom
from fastapi.testclient import TestClient
from sqlalchemy import select, text


def manual(engine, name):
    return SupplierService(engine).save(SupplierSave(name=name), ACTOR)


def test_manual_master_duplicate_names_edit_conflicts_and_ns_identity(setup, engine):
    _, rows = setup
    saved = manual(engine, rows[0].supplierName)
    assert saved.supplierId != rows[0].supplierId
    with engine.connect() as connection:
        row = connection.execute(select(suppliers).where(suppliers.c.id == saved.supplierId)).mappings().one()
        assert row["ns_account"] is None and row["ns_internal_id"] is None
        assert row["business_line"] == "ecommerce" and row["updated_by"] == ACTOR
    with pytest.raises(ApiError, match="已存在"):
        manual(engine, rows[0].supplierName)
    service = SupplierService(engine)
    updated = service.save(
        SupplierSave(supplierId=saved.supplierId, revision=1, name="修改后的电商供应商"), ACTOR
    )
    assert updated.revision == 2
    with pytest.raises(ApiError, match="已变化"):
        service.save(SupplierSave(supplierId=saved.supplierId, revision=1, name="旧窗口覆盖"), ACTOR)
    with pytest.raises(ApiError, match="不能在这里修改外贸"):
        service.save(SupplierSave(supplierId=rows[0].supplierId, revision=1, name="外贸被修改"), ACTOR)
    with pytest.raises(ApiError, match="服务身份只读"):
        service.save(SupplierSave(name="只读身份新增"), "service:test")


def test_same_supplier_name_same_company_has_independent_owners(setup, engine):
    service, trade_rows = setup
    trade = trade_rows[0]
    saved = manual(engine, trade.supplierName)
    persist(service, change([trade], member=1))
    body = OwnerChange(
        businessLine="ecommerce",
        items=[{"supplierId": saved.supplierId, "companyId": trade.companyId, "revision": 0}],
        memberId=2,
        effectiveDate=service.options().today,
    )
    preview = service.preview(body, ACTOR)
    assert preview.openTaskCount == 0 and not preview.transferAllowed
    service.save(OwnerSave(**body.model_dump(), previewToken=preview.previewToken), ACTOR)
    trade_result = service.browse(OwnerQuery())
    ecommerce = service.browse(OwnerQuery(businessLine="ecommerce"))
    assert len(ecommerce.items) == 1
    assert ecommerce.items[0].current.memberName == "范宇洁"
    assert (
        next(row for row in trade_result.items if row.companyId == trade.companyId).current.memberName
        == "王萍"
    )
    assert ecommerce.items[0].companyId == trade.companyId
    assert ecommerce.items[0].supplierName == trade.supplierName
    assert service.options("ecommerce").suppliers[0].id == saved.supplierId
    assert not service.options("ecommerce").transfer.allowed
    assert len(service.history(saved.supplierId, trade.companyId, "ecommerce").items) == 1
    with pytest.raises(ApiError, match="当前业务线"):
        service.history(saved.supplierId, trade.companyId)
    with pytest.raises(ApiError, match="当前业务线"):
        service.preview(body.model_copy(update={"businessLine": "trade"}), ACTOR)
    current = ecommerce.items[0]
    with pytest.raises(ApiError, match="不能交接外贸任务"):
        service.preview(
            body.model_copy(
                update={
                    "items": [
                        type(body.items[0])(
                            supplierId=current.supplierId,
                            companyId=current.companyId,
                            revision=current.revision,
                        )
                    ],
                    "transferOpenTasks": True,
                }
            ),
            ACTOR,
        )


def test_group_notify_profiles_and_counts_never_fall_back_to_other_line(setup, engine):
    _, rows = setup
    trade = rows[0]
    ecommerce = manual(engine, trade.supplierName)
    directory = SourceDirectory(engine)
    groups = SupplierGroupService(engine, directory, Wecom())
    profiles = SupplierProfileService(engine, directory)
    groups.save(GroupSave(supplierId=str(trade.supplierId), chatId="exact1", revision=0), ACTOR)
    ec_query = SupplierProfileQuery(businessLine="ecommerce")
    first = profiles.browse(ec_query, ACTOR)
    assert first.total == 1 and first.items[0].binding is None
    assert first.counts["bound"] == 0 and first.counts["unbound"] == 1
    groups.save(
        GroupSave(businessLine="ecommerce", supplierId=str(ecommerce.supplierId), chatId="other", revision=0),
        ACTOR,
    )
    profiles.set_notify(
        SupplierNotifySave(
            businessLine="ecommerce", supplierId=str(ecommerce.supplierId), enabled=False, revision=0
        ),
        ACTOR,
    )
    ec_result = profiles.browse(ec_query, ACTOR)
    assert ec_result.items[0].binding.chatId == "other" and not ec_result.items[0].notify.enabled
    assert ec_result.counts["bound"] == ec_result.counts["notifyOff"] == 1
    trade_result = profiles.browse(SupplierProfileQuery(), ACTOR)
    assert trade_result.items[0].binding.chatId == "exact1" and trade_result.items[0].notify.enabled
    assert groups.browse(GroupQuery(), ACTOR).items[0].chatId == "exact1"
    assert groups.browse(GroupQuery(businessLine="ecommerce"), ACTOR).items[0].chatId == "other"
    with pytest.raises(ApiError, match="供应商不存在"):
        profiles.set_notify(
            SupplierNotifySave(supplierId=str(ecommerce.supplierId), enabled=False, revision=1), ACTOR
        )
    assert (
        profiles.browse(SupplierProfileQuery(businessLine="ecommerce", supplierName="不存在"), ACTOR).total
        == 0
    )


def test_http_master_permissions_scope_validation_and_legacy_routes(context, engine, setup):
    _, rows = setup
    app = create_app(context.settings, context.ns, engine)
    with TestClient(app) as client:
        root = "/api/source/suppliers/ecommerce/save"
        assert client.post(root, json={"name": "电商专用"}).status_code == 401
        headers = {"Origin": context.settings.origin}
        assert (
            client.post(
                "/api/session",
                headers=headers,
                json={"username": "admin", "password": context.settings.admin_password},
            ).status_code
            == 200
        )
        result = client.post(root, headers=headers, json={"name": rows[0].supplierName})
        assert result.status_code == 200
        supplier_id = result.json()["supplierId"]
        assert (
            client.post(root, headers=headers, json={"name": "伪造来源", "businessLine": "trade"}).status_code
            == 400
        )
        assert client.post(root, headers=headers, json={"name": "   "}).status_code == 400
        for prefix in ("/api/task/supplier-groups", "/api/tasks/supplier-groups"):
            found = client.post(
                prefix + "/profiles/query", headers=headers, json={"businessLine": "ecommerce"}
            )
            assert found.status_code == 200 and found.json()["items"][0]["supplierId"] == str(supplier_id)
        assert client.get("/api/task/supplier-owners/options?businessLine=invalid").status_code == 400
        assert (
            client.post(
                "/api/task/supplier-groups/profiles/notify",
                headers=headers,
                json={"supplierId": str(supplier_id), "enabled": False, "revision": 0},
            ).status_code
            == 404
        )
        assert (
            client.post(
                root,
                headers={**headers, "Authorization": "Bearer " + context.settings.service_key},
                json={"name": "只读服务"},
            ).status_code
            == 403
        )


def test_migration_preserves_existing_ns_identity_and_supplier_settings(tmp_path):
    url = f"sqlite:///{tmp_path / 'before-supplier-lines.sqlite'}"
    config = _config(SCHEMA_INI, url)
    command.upgrade(config, "0065_source_logistics_lookup")
    engine = make_engine(url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO source_suppliers (id,ns_account,ns_internal_id,name,name_normalized) VALUES (17,'prod','77','原外贸供应商','原外贸供应商')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO task_supplier_settings (supplier_id,notify_enabled,updated_by) VALUES (17,0,'user:original')"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as connection:
            row = connection.execute(select(suppliers).where(suppliers.c.id == 17)).mappings().one()
            assert row["business_line"] == "trade" and row["ns_internal_id"] == "77"
            assert row["revision"] == 1 and row["updated_by"] == ""
            assert (
                connection.execute(
                    text("SELECT notify_enabled FROM task_supplier_settings WHERE supplier_id=17")
                ).scalar()
                == 0
            )
        command.downgrade(config, "0065_source_logistics_lookup")
        with engine.connect() as connection:
            assert (
                connection.execute(text("SELECT ns_internal_id FROM source_suppliers WHERE id=17")).scalar()
                == "77"
            )
        command.upgrade(config, "head")
        ecommerce = manual(engine, "新增后禁止丢失的电商主档")
        with pytest.raises(RuntimeError, match="禁止自动降级"):
            command.downgrade(config, "0065_source_logistics_lookup")
        with engine.connect() as connection:
            assert (
                connection.execute(
                    select(suppliers.c.business_line).where(suppliers.c.id == ecommerce.supplierId)
                ).scalar()
                == "ecommerce"
            )
    finally:
        engine.dispose()
