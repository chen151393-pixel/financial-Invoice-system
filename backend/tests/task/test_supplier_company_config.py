"""采购抬头开票群、通知与负责人独立配置，旧默认不迁移或覆盖。"""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from alembic import command
from backend.app import create_app
from backend.core.errors import ApiError
from backend.manage import SCHEMA_INI, _config
from backend.modules.review.public import ApprovedLine, ReviewApproved
from backend.modules.source.public import SourceDirectory
from backend.modules.task.dao import supplier_company_config_dao as pair_dao
from backend.modules.task.dao import supplier_group_dao, supplier_setting_dao, task_dao
from backend.modules.task.dto.supplier_configuration_dto import ConfigurationChange, ConfigurationSave
from backend.modules.task.dto.supplier_group_dto import SupplierProfileQuery
from backend.modules.task.service import supplier_configuration_service as configuration
from backend.modules.task.service.supplier_company_reader import group_for_task, notify_for_pairs
from backend.modules.task.service.supplier_profile_service import SupplierProfileService
from backend.modules.task.service.task_generation_service import on_review_approved
from backend.tests.test_source_storage import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_configuration import unified as unified
from backend.tests.test_supplier_owners import ACTOR
from backend.tests.test_supplier_owners import setup as setup
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError


def body(service, row, *, chat="exact1", notify=True, owner=False):
    detail = service.detail(row.supplierId, "trade", ACTOR, row.companyId)
    return ConfigurationChange(
        supplierId=row.supplierId,
        companyId=row.companyId,
        companyRevision=detail.companyRevision,
        inheritedRevision=detail.inheritedRevision,
        groupRevision=detail.profile.binding.revision if detail.profile.binding else 0,
        notifyRevision=detail.profile.notify.revision,
        notifyEnabled=notify,
        chatId=chat,
        ownerChanges=[
            {
                "companyId": row.companyId,
                "revision": row.revision,
                "memberId": 1,
                "effectiveDate": detail.options.today,
            }
        ]
        if owner
        else [],
    )


def save(service, change, token=None):
    preview = token or service.preview(change, ACTOR).previewToken
    return service.save(ConfigurationSave(**change.model_dump(), previewToken=preview), ACTOR)


def test_each_company_has_its_own_group_notify_and_row(unified, engine):
    service, rows, _ = unified
    first, second = body(service, rows[0]), body(service, rows[1], chat="exact2", notify=False)
    first_token = service.preview(first, ACTOR).previewToken
    second_token = service.preview(second, ACTOR).previewToken
    save(service, first, first_token)
    save(service, second, second_token)
    with engine.connect() as connection:
        a = group_for_task(connection, {"supplier_id": rows[0].supplierId, "company_id": rows[0].companyId})
        b = group_for_task(connection, {"supplier_id": rows[1].supplierId, "company_id": rows[1].companyId})
        assert a["chat_id"] == "exact1" and a["enabled"]
        assert b["chat_id"] == "exact2" and not b["enabled"]
        assert supplier_group_dao.by_supplier(connection, rows[0].supplierId) is None
        assert supplier_setting_dao.get(connection, rows[0].supplierId) is None
        assert notify_for_pairs(connection, [(row.supplierId, row.companyId) for row in rows]) == {
            (rows[0].supplierId, rows[0].companyId): True,
            (rows[1].supplierId, rows[1].companyId): False,
        }
    profile = SupplierProfileService(engine, SourceDirectory(engine)).browse(SupplierProfileQuery(), ACTOR)
    purchases = {row.companyId: row for row in profile.items[0].procurements}
    assert len(purchases) == 2
    assert purchases[rows[0].companyId].binding.chatId == "exact1"
    assert purchases[rows[1].companyId].binding.chatId == "exact2"
    assert not purchases[rows[1].companyId].notify.enabled
    assert not any(row.inherited for row in purchases.values())
    with pytest.raises(ApiError, match="变化"):
        save(service, first, first_token)


def test_legacy_default_is_preserved_and_inherited_change_invalidates_preview(unified, engine):
    service, rows, _ = unified
    now = datetime.now(UTC).replace(tzinfo=None)
    with engine.begin() as connection:
        supplier_group_dao.insert_group(
            connection,
            {
                "supplier_id": rows[0].supplierId,
                "chat_id": "exact1",
                "group_name": "旧供应商默认群",
                "owner_name": "旧群主",
                "owner_userid": "owner1",
                "enabled": True,
                "updated_by": ACTOR,
            },
            now,
        )
    change = body(service, rows[0], chat="exact2")
    token = service.preview(change, ACTOR).previewToken
    with engine.begin() as connection:
        current = supplier_group_dao.by_supplier(connection, rows[0].supplierId)
        supplier_group_dao.update_group(connection, current["id"], 1, {"group_name": "默认群已变化"}, now)
    with pytest.raises(ApiError, match="变化"):
        save(service, change, token)
    save(service, body(service, rows[0], chat="exact2"))
    untouched = service.detail(rows[1].supplierId, "trade", ACTOR, rows[1].companyId)
    assert untouched.inherited and untouched.profile.binding.chatId == "exact1"
    with engine.connect() as connection:
        assert supplier_group_dao.by_supplier(connection, rows[0].supplierId)["group_name"] == "默认群已变化"
        assert pair_dao.get(connection, rows[1].supplierId, rows[1].companyId) is None


def test_pair_and_owner_write_roll_back_together(unified, engine, monkeypatch):
    service, rows, _ = unified
    change = body(service, rows[0], owner=True)
    token = service.preview(change, ACTOR).previewToken

    def fail(*args):
        raise SQLAlchemyError("合成写入失败")

    monkeypatch.setattr(configuration, "apply_owner_change", fail)
    with pytest.raises(ApiError) as error:
        save(service, change, token)
    assert error.value.status == 503
    with engine.connect() as connection:
        assert pair_dao.get(connection, rows[0].supplierId, rows[0].companyId) is None


def test_closed_company_does_not_stop_other_company_task_generation(unified, engine):
    service, rows, _ = unified
    save(service, body(service, rows[0], notify=False))
    save(service, body(service, rows[1], chat="exact2"))
    lines = tuple(
        ApprovedLine(
            index,
            index,
            index,
            row.supplierId,
            row.companyId,
            f"SUB-{index}",
            "CNY",
            Decimal("1"),
            "瓶",
            Decimal("10"),
            index,
        )
        for index, row in enumerate(rows, 1)
    )
    with engine.begin() as connection:
        on_review_approved(connection, ReviewApproved(1, None, "prod", 1, "CD870", 1, ACTOR, lines))
        tasks = task_dao.by_review(connection, 1)
    assert len(tasks) == 1 and tasks[0]["company_id"] == rows[1].companyId


def test_empty_migration_can_roll_back_but_configured_data_cannot(unified, engine):
    service, rows, _ = unified
    config = _config(SCHEMA_INI, engine.url.render_as_string(hide_password=False))
    command.downgrade(config, "0072_writeback_business_line")
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert not pair_dao.by_suppliers(connection)
    save(service, body(service, rows[0]))
    with pytest.raises(RuntimeError, match="禁止自动降级"):
        command.downgrade(config, "0072_writeback_business_line")
    with engine.connect() as connection:
        assert pair_dao.get(connection, rows[0].supplierId, rows[0].companyId)["chat_id"] == "exact1"


def test_scoped_http_detail_and_cross_company_write_rejected(unified, engine, context):
    service, rows, _ = unified
    url = f"/api/task/supplier-configurations/{rows[0].supplierId}"
    with TestClient(create_app(context.settings, context.ns, engine)) as client:
        assert client.get(url, params={"companyId": rows[0].companyId}).status_code == 401
        headers = {"Origin": context.settings.origin}
        client.post(
            "/api/session",
            headers=headers,
            json={"username": "admin", "password": context.settings.admin_password},
        )
        response = client.get(url, params={"companyId": rows[0].companyId})
        assert response.status_code == 200 and response.json()["companyId"] == rows[0].companyId
        assert [row["companyId"] for row in response.json()["owners"]] == [rows[0].companyId]
        assert (
            client.get(url, params={"companyId": rows[0].companyId, "businessLine": "ecommerce"}).status_code
            == 404
        )
        data = body(service, rows[0], owner=True).model_dump(mode="json")
        data["ownerChanges"][0]["companyId"] = rows[1].companyId
        assert (
            client.post("/api/task/supplier-configurations/preview", headers=headers, json=data).status_code
            == 400
        )
