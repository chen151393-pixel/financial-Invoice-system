"""采购负责人候选与提交校验共用部门边界，不清除已有历史。"""

from datetime import UTC, datetime

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.modules.identity.dao import department_dao, user_dao
from backend.modules.task.dao import supplier_group_dao, supplier_owner_dao, supplier_setting_dao
from backend.modules.task.dto.supplier_configuration_dto import ConfigurationSave
from backend.modules.task.dto.supplier_owner_dto import OwnerQuery, OwnerSave
from backend.tests.test_source_storage import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_configuration import body_for
from backend.tests.test_supplier_configuration import unified as unified
from backend.tests.test_supplier_owners import ACTOR, change, persist
from backend.tests.test_supplier_owners import setup as setup
from fastapi.testclient import TestClient
from sqlalchemy import text


def departments(connection):
    now = datetime.now(UTC).replace(tzinfo=None)
    department_dao.save_all(
        connection,
        [
            {"open_department_id": "purchase", "parent_open_id": "0", "name": "采购部"},
            {"open_department_id": "purchase-child", "parent_open_id": "purchase", "name": "电商采购"},
            {"open_department_id": "finance", "parent_open_id": "0", "name": "财务部"},
        ],
        now,
    )
    return {row["open_department_id"]: row["id"] for row in department_dao.all_departments(connection)}, now


def test_search_only_active_purchase_and_descendants_without_duplicates(setup, engine):
    service, _ = setup
    with engine.begin() as connection:
        ids, now = departments(connection)
        user_dao.replace_departments(
            connection, 1, [ids["purchase"], ids["purchase-child"]], now
        )
        user_dao.replace_departments(connection, 2, [ids["purchase-child"]], now)
        user_dao.replace_departments(connection, 3, [ids["finance"]], now)
    assert [item["name"] for item in service.members("")["items"]] == ["王萍", "范宇洁"]
    assert [item["name"] for item in service.members(" 宇洁 ")["items"]] == ["范宇洁"]
    assert service.members("徐彩凤")["items"] == []
    assert [item.name for item in service.options().members] == ["王萍", "范宇洁"]
    with engine.begin() as connection:
        connection.execute(text("UPDATE identity_users SET active=0 WHERE id=2"))
    assert service.members("范宇洁")["items"] == []


def test_department_change_after_preview_rejected_and_history_remains(setup, engine):
    service, rows = setup
    persist(service, change([rows[0]], member=3))
    current = service.browse(OwnerQuery()).items[0]
    body = change([current], member=3)
    preview = service.preview(body, ACTOR)
    with engine.begin() as connection:
        ids, now = departments(connection)
        user_dao.replace_departments(connection, 3, [ids["finance"]], now)
    with pytest.raises(ApiError, match="采购部门"):
        service.save(OwnerSave(**body.model_dump(), previewToken=preview.previewToken), ACTOR)
    assert len(service.history(current.supplierId, current.companyId).items) == 1
    with pytest.raises(ApiError, match="采购部门"):
        service.preview(body, ACTOR)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE identity_departments SET active=0 WHERE open_department_id='purchase'")
        )
    assert service.members("")["items"] == []


def test_member_search_http_authentication_and_query_validation(context, engine, setup):
    with TestClient(create_app(context.settings, context.ns, engine)) as client:
        url = "/api/task/supplier-owners/members"
        assert client.get(url).status_code == 401
        assert (
            client.post(
                "/api/session",
                headers={"Origin": context.settings.origin},
                json={"username": "admin", "password": context.settings.admin_password},
            ).status_code
            == 200
        )
        response = client.get(url, params={"query": "王"})
        assert response.status_code == 200 and [item["name"] for item in response.json()["items"]] == ["王萍"]
        assert client.get(url, params={"query": "x" * 101}).status_code == 400


def test_unified_save_rechecks_department_before_any_configuration_write(unified, engine):
    service, rows, _ = unified
    body = body_for(rows)
    preview = service.preview(body, ACTOR)
    with engine.begin() as connection:
        ids, now = departments(connection)
        user_dao.replace_departments(connection, 1, [ids["finance"]], now)
    with pytest.raises(ApiError, match="采购部门"):
        service.save(ConfigurationSave(**body.model_dump(), previewToken=preview.previewToken), ACTOR)
    with engine.connect() as connection:
        assert supplier_group_dao.by_supplier(connection, body.supplierId) is None
        assert supplier_setting_dao.get(connection, body.supplierId) is None
        assert supplier_owner_dao.records(connection) == []
