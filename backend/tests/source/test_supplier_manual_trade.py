"""外贸手工建档、业务线隔离及选填采购配置；只使用隔离数据库。"""

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.modules.source.dao import supplier_dao
from backend.modules.source.dto.supplier_dto import SupplierSave
from backend.modules.source.entity import suppliers
from backend.modules.source.public import SourceDirectory, purchase_lines, supplier_line_ids
from backend.modules.source.service.supplier_service import SupplierService
from backend.modules.task.dto.supplier_configuration_dto import ConfigurationChange, ConfigurationSave
from backend.modules.task.dto.supplier_group_dto import SupplierProfileQuery
from backend.modules.task.service.supplier_configuration_service import SupplierConfigurationService
from backend.modules.task.service.supplier_group_service import SupplierGroupService
from backend.modules.task.service.supplier_profile_service import SupplierProfileService
from backend.tests.test_source_storage import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_owners import ACTOR
from backend.tests.test_supplier_owners import setup as setup
from backend.tests.test_supplier_profiles import Wecom
from fastapi.testclient import TestClient
from sqlalchemy import select


def test_trade_name_only_is_local_and_visible_without_purchase_orders(setup, engine):
    result = SupplierService(engine).save(SupplierSave(name="新增外贸手工供应商"), ACTOR, "trade")
    assert result.businessLine == "trade" and result.revision == 1
    with engine.connect() as connection:
        row = (
            connection.execute(select(suppliers).where(suppliers.c.id == result.supplierId)).mappings().one()
        )
        assert row["ns_account"] is None and row["ns_internal_id"] is None
        assert row["updated_by"] == ACTOR and row["business_line"] == "trade"
    profiles = SupplierProfileService(engine, SourceDirectory(engine))
    found = profiles.browse(SupplierProfileQuery(supplierName=result.name), ACTOR)
    assert found.total == 1
    profile = found.items[0]
    assert profile.supplierId == str(result.supplierId)
    assert profile.binding is None and profile.notify.enabled
    assert profile.owners[0].current is None and profile.ownerStatus == "unassigned"
    assert (
        profiles.browse(SupplierProfileQuery(businessLine="ecommerce", supplierName=result.name), ACTOR).total
        == 0
    )


def test_trade_duplicates_include_ns_records_but_allow_same_name_in_other_line(setup, engine):
    _, rows = setup
    service = SupplierService(engine)
    with pytest.raises(ApiError, match="外贸供应商已存在") as duplicate:
        service.save(SupplierSave(name=rows[0].supplierName), ACTOR, "trade")
    assert duplicate.value.status == 409
    trade = service.save(SupplierSave(name="手工外贸同名检查"), ACTOR, "trade")
    ecommerce = service.save(SupplierSave(name="手工外贸同名检查"), ACTOR)
    assert trade.supplierId != ecommerce.supplierId
    with pytest.raises(ApiError, match="外贸供应商已存在"):
        service.save(SupplierSave(name="  手工外贸同名检查  "), ACTOR, "trade")


def test_manual_edit_preserves_ns_source_and_business_line_and_revision(setup, engine):
    _, rows = setup
    service = SupplierService(engine)
    trade = service.save(SupplierSave(name="外贸人工主档"), ACTOR, "trade")
    updated = service.save(
        SupplierSave(supplierId=trade.supplierId, name="外贸人工改名", revision=1), ACTOR, "trade"
    )
    assert updated.revision == 2 and updated.businessLine == "trade"
    with pytest.raises(ApiError, match="主档已变化"):
        service.save(SupplierSave(supplierId=trade.supplierId, name="旧版本改名", revision=1), ACTOR, "trade")
    with pytest.raises(ApiError, match="属于其他业务线"):
        service.save(SupplierSave(supplierId=trade.supplierId, name="跨线改名", revision=2), ACTOR)


def test_ns_name_edit_preserves_source_identity_and_purchase_evidence(setup, engine):
    _, rows = setup
    service = SupplierService(engine)
    supplier_id = int(rows[0].supplierId)
    with engine.connect() as connection:
        original = connection.execute(select(suppliers).where(suppliers.c.id == supplier_id)).mappings().one()
        line_ids = supplier_line_ids(connection, supplier_id)
        before = purchase_lines(connection, line_ids)
        assert before
    renamed = service.save(
        SupplierSave(supplierId=supplier_id, name="本地显示名称", revision=original["revision"]),
        ACTOR,
        "trade",
    )
    profiles = SupplierProfileService(engine, SourceDirectory(engine))
    for line in ("all", "trade"):
        found = profiles.browse(SupplierProfileQuery(businessLine=line, supplierName="本地显示名称"), ACTOR)
        assert found.total == 1 and found.items[0].supplierName == "本地显示名称"
        assert found.items[0].nsInternalId == original["ns_internal_id"]
    with engine.begin() as connection:
        assert purchase_lines(connection, line_ids) == before
        supplier_dao.upsert(
            connection,
            original["ns_account"],
            {"ns_internal_id": original["ns_internal_id"], "name": "NS 后续同步名称"},
            original["updated_at"],
        )
    found = profiles.browse(SupplierProfileQuery(businessLine="trade", supplierName="NS 后续同步名称"), ACTOR)
    assert found.items[0].supplierName == renamed.name
    with pytest.raises(ApiError, match="外贸供应商已存在"):
        service.save(SupplierSave(name=renamed.name), ACTOR, "trade")
    restored = service.save(
        SupplierSave(supplierId=supplier_id, name="NS 后续同步名称", revision=renamed.revision),
        ACTOR,
        "trade",
    )
    with engine.connect() as connection:
        assert (
            connection.scalar(select(suppliers.c.display_name).where(suppliers.c.id == supplier_id)) is None
        )
    assert restored.revision == renamed.revision + 1


@pytest.mark.parametrize("mode", ["notify", "group", "owner", "all"])
def test_trade_optional_configuration_can_be_saved_independently(setup, engine, mode):
    owners, _ = setup
    supplier = SupplierService(engine).save(SupplierSave(name="外贸选填配置"), ACTOR, "trade")
    groups = SupplierGroupService(engine, SourceDirectory(engine), Wecom())
    service = SupplierConfigurationService(engine, groups)
    has_owner, has_group = mode in ("owner", "all"), mode in ("group", "all")
    body = ConfigurationChange(
        supplierId=supplier.supplierId,
        businessLine="trade",
        notifyEnabled=mode != "notify",
        notifyRevision=0,
        groupRevision=0,
        chatId="exact1" if has_group else None,
        ownerChanges=[{"memberId": 1, "revision": 0, "effectiveDate": owners.options().today}]
        if has_owner
        else [],
    )
    preview = service.preview(body, ACTOR)
    saved = service.save(ConfigurationSave(**body.model_dump(), previewToken=preview.previewToken), ACTOR)
    detail = service.detail(supplier.supplierId, "trade", ACTOR)
    assert saved.savedOwners == int(has_owner)
    assert detail.profile.notify.enabled is (mode != "notify")
    assert (detail.profile.binding is not None) is has_group
    assert (detail.owners[0].current is not None) is has_owner
    if has_owner:
        assert detail.owners[0].current.memberName == "王萍"
    with pytest.raises(ApiError, match="不属于当前业务线"):
        service.detail(supplier.supplierId, "ecommerce", ACTOR)


def test_trade_creation_http_auth_validation_and_scope(context, engine, setup):
    app = create_app(context.settings, context.ns, engine)
    with TestClient(app) as client:
        root = "/api/source/suppliers/trade/save"
        assert client.post(root, json={"name": "接口外贸供应商"}).status_code == 401
        headers = {"Origin": context.settings.origin}
        assert (
            client.post(
                "/api/session",
                headers=headers,
                json={
                    "username": "admin",
                    "password": context.settings.admin_password,
                },
            ).status_code
            == 200
        )
        result = client.post(root, headers=headers, json={"name": "接口外贸供应商", "revision": 0})
        assert result.status_code == 200 and result.json()["businessLine"] == "trade"
        assert client.post(root, headers=headers, json={"name": "接口外贸供应商"}).status_code == 409
        for payload in (
            {"name": "  "},
            {"name": "伪造身份", "nsInternalId": "11"},
            {"name": "跨线", "businessLine": "ecommerce"},
        ):
            assert client.post(root, headers=headers, json=payload).status_code == 400
        assert (
            client.post(
                "/api/source/suppliers/all/save", headers=headers, json={"name": "全部不是业务线"}
            ).status_code
            == 400
        )
        assert (
            client.post(
                root,
                headers={**headers, "Authorization": "Bearer " + context.settings.service_key},
                json={"name": "只读服务建档"},
            ).status_code
            == 403
        )
