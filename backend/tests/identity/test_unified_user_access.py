"""成员业务分工、角色和状态同一事务保存，版本冲突与中途故障全部回滚。"""

from datetime import UTC, datetime

import pytest
from backend.app import create_app
from backend.modules.identity.dao import directory_preview_dao, user_dao
from backend.tests.test_source_storage import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_supplier_owners import setup as setup
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError


@pytest.fixture
def member_editor(context, engine, setup):
    with engine.begin() as connection:
        directory_preview_dao.replace_users(connection, ["owner-1"], "user:admin", datetime.now(UTC))
    with TestClient(create_app(context.settings, context.ns, engine)) as client:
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
        url = "/api/identity/users/1/access"
        detail = client.get(url).json()
        body = {
            "roles": ["purchaser"],
            "customRoles": True,
            "enabled": True,
            "version": detail["preview"]["version"],
            "business": {"businessLines": ["ecommerce"], "revision": detail["business"]["revision"]},
        }
        yield client, headers, url, body


def test_save_all_fields_and_audits_together(member_editor, engine):
    client, headers, url, body = member_editor
    response = client.put(url, headers=headers, json=body)
    assert response.status_code == 200, response.text
    detail = client.get(url).json()
    assert detail["enabled"] and detail["customRoles"] and detail["personalRoles"] == ["purchaser"]
    assert detail["business"]["businessLines"] == ["ecommerce"]
    assert detail["business"]["dutyType"] == "purchase"
    assert detail["business"]["revision"] == body["business"]["revision"] + 1
    with engine.connect() as connection:
        actions = (
            connection.execute(
                text(
                    "SELECT action FROM identity_audit WHERE action IN ('user_business','user_access') ORDER BY id"
                )
            )
            .scalars()
            .all()
        )
    assert actions == ["user_business", "user_access"]


@pytest.mark.parametrize("changed", ["business", "access"])
def test_either_version_conflict_prevents_other_changes(member_editor, engine, changed):
    client, headers, url, body = member_editor
    with engine.begin() as connection:
        if changed == "business":
            user_dao.set_business_lines(connection, 1, ["trade"], 1, datetime.now(UTC))
        else:
            user_dao.replace_roles(connection, 1, ["viewer"], True, "user:another", datetime.now(UTC))
    assert client.put(url, headers=headers, json=body).status_code == 409
    with engine.connect() as connection:
        row = user_dao.get(connection, 1)
        assert not row["enabled"]
        if changed == "business":
            assert row["business_lines"] == ["trade"] and row["business_revision"] == 2
            assert user_dao.roles_by_user(connection).get(1, set()) == set()
        else:
            assert row["business_lines"] == ["trade", "ecommerce"] and row["business_revision"] == 1
            assert user_dao.roles_by_user(connection)[1] == {"viewer"}


def test_failure_after_business_write_rolls_back_business_roles_and_audits(
    member_editor, engine, monkeypatch
):
    client, headers, url, body = member_editor

    def fail(*args):
        raise SQLAlchemyError("合成数据库写入故障")

    monkeypatch.setattr(user_dao, "set_enabled", fail)
    assert client.put(url, headers=headers, json=body).status_code == 503
    with engine.connect() as connection:
        row = user_dao.get(connection, 1)
        assert row["business_lines"] == ["trade", "ecommerce"] and row["business_revision"] == 1
        assert not row["enabled"] and not row["custom_roles"]
        assert user_dao.roles_by_user(connection).get(1, set()) == set()
        assert (
            connection.execute(
                text("SELECT count(*) FROM identity_audit WHERE action IN ('user_business','user_access')")
            ).scalar()
            == 0
        )


def test_unmatched_department_can_keep_business_while_updating_access(member_editor, engine):
    client, headers, url, _ = member_editor
    with engine.begin() as connection:
        user_dao.replace_departments(connection, 1, [], datetime.now(UTC))
    detail = client.get(url).json()
    assert not detail["business"]["allowed"]
    body = {
        "roles": ["viewer"],
        "customRoles": True,
        "enabled": False,
        "version": detail["preview"]["version"],
        "business": {"businessLines": [], "revision": detail["business"]["revision"]},
    }
    assert client.put(url, headers=headers, json=body).status_code == 400
    assert client.get(url).json()["personalRoles"] == []
    body["business"]["businessLines"] = detail["business"]["businessLines"]
    assert client.put(url, headers=headers, json=body).status_code == 200
    detail = client.get(url).json()
    assert detail["personalRoles"] == ["viewer"] and detail["business"]["revision"] == 1
