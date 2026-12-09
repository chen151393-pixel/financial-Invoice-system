"""财务与采购分工分别保存，不授予权限，提交时重验采购业务归属。"""

from datetime import UTC, datetime

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.modules.identity.dao import user_dao
from backend.modules.identity.dto.user_business_dto import UserBusinessSave
from backend.modules.identity.policy.directory_display_policy import covered_departments
from backend.modules.identity.public import assignment_members
from backend.modules.task.dao import supplier_group_dao, supplier_owner_dao, supplier_setting_dao
from backend.modules.task.dto.supplier_configuration_dto import ConfigurationSave
from backend.tests.test_source_storage import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_configuration import body_for
from backend.tests.test_supplier_configuration import unified as unified
from backend.tests.test_supplier_member_options import departments
from backend.tests.test_supplier_owners import ACTOR
from backend.tests.test_supplier_owners import setup as setup
from fastapi.testclient import TestClient
from pydantic import ValidationError


def test_http_department_decides_single_duty_and_preserves_access(context, engine, setup):
    now = datetime.now(UTC).replace(tzinfo=None)
    with engine.begin() as connection:
        ids, _ = departments(connection)
        user_dao.replace_departments(connection, 1, [ids["purchase"]], now)
        user_dao.replace_departments(connection, 2, [ids["finance"]], now)
        before = user_dao.get(connection, 1)
        roles = user_dao.roles_by_user(connection)
    with TestClient(create_app(context.settings, context.ns, engine)) as client:
        url = "/api/identity/users/1/business"
        assert client.get(url).status_code == 401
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
        detail = client.get(url).json()
        assert detail["dutyType"] == "purchase" and detail["dutyLabel"] == "采购"
        body = {"businessLines": ["ecommerce"], "revision": detail["revision"]}
        response = client.put(url, headers=headers, json=body)
        assert response.status_code == 200, response.text
        assert response.json()["businessLines"] == ["ecommerce"]
        assert response.json()["finance"]["lines"] == []
        assert client.put(url, headers=headers, json=body).status_code == 409
        overview = client.get("/api/identity/access").json()
        person = next(row for row in overview["users"] if row["id"] == 1)
        assert person["dutyType"] == "purchase" and person["businessLines"] == ["ecommerce"]
        assert person["financeBusinessLines"] == []
        finance_detail = client.get("/api/identity/users/2/business").json()
        assert finance_detail["dutyType"] == "finance"
        assert (
            client.put(
                "/api/identity/users/2/business",
                headers=headers,
                json={"businessLines": ["trade"], "revision": 1},
            ).status_code
            == 200
        )
        # 岗位不接受前端覆盖，旧客户端也不能越过飞书部门分工。
        denied = client.put(
            "/api/identity/users/2/business",
            headers=headers,
            json={
                "purchase": ["trade"],
                "finance": [],
                "revision": 2,
            },
        )
        assert denied.status_code == 400
        assert client.put(url, headers=headers, json={**body, "dutyType": "finance"}).status_code == 400
    with engine.begin() as connection:
        user = user_dao.get(connection, 1)
        for key in ("enabled", "active", "custom_roles", "user_id", "name"):
            assert user[key] == before[key]
        assert user_dao.roles_by_user(connection) == roles
        assert user_dao.departments_by_user(connection, [1])[1] == {ids["purchase"]}
        # 通讯录再次同步人员基础信息不会覆盖本地负责业务。
        user_dao.save(connection, user, now)
        assert user_dao.get(connection, 1)["business_lines"] == ["ecommerce"]
        assert [
            row["id"]
            for row in assignment_members(connection, directory_group="finance", business_line="trade")
        ] == ["2"]
    service, _ = setup
    assert "王萍" not in [row["name"] for row in service.members("", "trade")["items"]]
    assert "王萍" in [row["name"] for row in service.members("", "ecommerce")["items"]]


def test_missing_business_assignment_is_not_inferred_from_name_or_department(engine, setup):
    service, _ = setup
    with engine.begin() as connection:
        user_dao.set_business_lines(connection, 1, [], 1, datetime.now(UTC))
    assert service.members("王萍", "trade")["items"] == []
    assert service.members("王萍", "ecommerce")["items"] == []


def test_save_rechecks_business_assignment_atomically(unified, engine):
    service, rows, _ = unified
    body = body_for(rows)
    preview = service.preview(body, ACTOR)
    with engine.begin() as connection:
        user_dao.set_business_lines(connection, 1, ["ecommerce"], 1, datetime.now(UTC))
    with pytest.raises(ApiError):
        service.save(ConfigurationSave(**body.model_dump(), previewToken=preview.previewToken), ACTOR)
    with engine.connect() as connection:
        assert supplier_group_dao.by_supplier(connection, body.supplierId) is None
        assert supplier_setting_dao.get(connection, body.supplierId) is None
        assert supplier_owner_dao.records(connection) == []


@pytest.mark.parametrize("purchase", [["other"], ["trade", "trade"]])
def test_invalid_or_duplicate_business_codes_rejected(purchase):
    with pytest.raises(ValidationError):
        UserBusinessSave(businessLines=purchase, revision=0)


def test_dual_legacy_duties_cannot_be_saved():
    with pytest.raises(ValidationError, match="不能同时"):
        UserBusinessSave(purchase=["ecommerce"], finance=["trade"], revision=0)


def test_department_conflict_blocks_assignment_and_candidates(context, engine, setup):
    now = datetime.now(UTC).replace(tzinfo=None)
    with engine.begin() as connection:
        ids, _ = departments(connection)
        user_dao.replace_departments(connection, 1, [ids["purchase"], ids["finance"]], now)
        assert (
            assignment_members(connection, directory_group="purchase", query="王萍", business_line="trade")
            == []
        )
        assert (
            assignment_members(connection, directory_group="finance", query="王萍", business_line="trade")
            == []
        )
    with TestClient(create_app(context.settings, context.ns, engine)) as client:
        headers = {"Origin": context.settings.origin}
        client.post(
            "/api/session",
            headers=headers,
            json={"username": "admin", "password": context.settings.admin_password},
        )
        detail = client.get("/api/identity/users/1/business").json()
        assert detail["dutyType"] is None and not detail["allowed"]
        response = client.put(
            "/api/identity/users/1/business",
            headers=headers,
            json={"businessLines": [], "revision": detail["revision"]},
        )
        assert response.status_code == 400 and "同时匹配" in response.text


@pytest.mark.parametrize("name", ["财务", "财务部", "财务组"])
def test_finance_group_and_descendants_match(name):
    _, groups = covered_departments(
        [
            {"id": 1, "open_department_id": "finance", "parent_open_id": "0", "name": name, "active": True},
            {
                "id": 2,
                "open_department_id": "child",
                "parent_open_id": "finance",
                "name": "业务小组",
                "active": True,
            },
        ]
    )
    assert groups["finance"] == {1, 2}
    assert groups["purchase"] == set()
