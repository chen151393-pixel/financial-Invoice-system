"""使用本地飞书替身，验证过期人员删除、历史追溯和再次同步。"""

from backend.modules.identity.dao import audit_dao
from backend.modules.identity.entity import audit
from backend.modules.identity.public import actor_names, assignment_members
from backend.modules.identity.service.directory_sync_service import DirectorySyncService
from backend.tests.identity.test_directory_selection import enable, preview, submit
from backend.tests.identity.test_directory_selection import system as system
from backend.tests.identity.test_feishu_login import FINANCE, PURCHASE, feishu_login
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError


def member(client):
    return client.get("/api/identity/users?directory_group=purchase").json()["items"][0]


def test_delete_preserves_history_and_requires_new_authorization_on_reimport(system, context):
    app, client, feishu, headers = system
    assert submit(client, headers, preview(client, headers), users=["u-zhang"]).is_success
    user = member(client)
    base = f"/api/identity/users/{user['id']}"
    assert enable(client, headers, user).is_success
    assert client.put(
        base + "/business", headers=headers, json={"businessLines": ["trade"], "revision": 0}
    ).is_success
    signed, _, _ = feishu_login(app, context.settings, feishu, "u-zhang")
    assert signed.get("/api/session").is_success
    assert submit(client, headers, preview(client, headers), users=["u-wang"]).is_success
    stale_preview = preview(client, headers)
    expired = member(client)
    assert expired["inactiveReason"] == "已不在同步范围内" and expired["deletion"]["allowed"]
    body = {"requestId": expired["deletion"]["requestId"]}
    for _ in range(2):
        result = client.post(base + "/delete", headers=headers, json=body)
        assert result.json() == {"deleted": True}
    assert signed.get("/api/session").status_code == 401
    assert client.get("/api/identity/users?query=张").json()["total"] == 0
    overview = client.get("/api/identity/access").json()
    assert [u["name"] for u in overview["users"]] == ["王财务"]
    assert PURCHASE not in {d["openDepartmentId"] for d in overview["importedDepartments"]}
    assert client.get(base + "/access").status_code == 404
    assert client.get(base + "/business").status_code == 404
    assert enable(client, headers, user, enabled=False).status_code == 404
    assert submit(client, headers, stale_preview, users=["u-zhang"]).status_code == 409
    with context.engine.connect() as connection:
        assert actor_names(connection, ["user:fs:u-zhang"]) == {"user:fs:u-zhang": "张采购"}
        assert assignment_members(connection, directory_group="purchase") == []
        record = connection.execute(select(audit).where(audit.c.action == "user_delete")).one()
        assert record.actor == "user:admin" and record.target == str(user["id"])
        assert record.detail["roles"] == ["purchaser"] and record.detail["businessLines"] == ["trade"]
    DirectorySyncService(context.engine, feishu).sync("schedule", "system")
    assert client.get("/api/identity/users?query=张").json()["total"] == 0
    result = submit(client, headers, preview(client, headers), users=["u-zhang"])
    assert result.json()["run"]["usersAdded"] == 1
    restored = member(client)
    assert restored["id"] == user["id"] and not restored["enabled"]
    assert not restored["personalRoles"] and not restored["businessLines"]
    assert client.post(base + "/delete", headers=headers, json=body).status_code == 409


def test_only_out_of_scope_is_deletable_and_version_is_rechecked(system, context):
    app, client, feishu, headers = system
    assert submit(
        client, headers, preview(client, headers), departments=[FINANCE], users=["u-zhang"]
    ).is_success
    user = member(client)
    url = f"/api/identity/users/{user['id']}/delete"
    for row in client.get("/api/identity/access").json()["users"]:
        assert not row["deletion"]["allowed"] and row["deletion"]["reason"]
        assert (
            client.post(
                f"/api/identity/users/{row['id']}/delete", headers=headers, json={"requestId": "a" * 64}
            ).status_code
            == 409
        )
    wang = next(u for u in client.get("/api/identity/access").json()["users"] if u["name"] == "王财务")
    assert enable(client, headers, wang, roles=["finance"]).is_success
    signed, _, _ = feishu_login(app, context.settings, feishu, "u-wang")
    assert submit(client, headers, preview(client, headers), departments=[FINANCE]).is_success
    body = {"requestId": member(client)["deletion"]["requestId"]}
    assert signed.post(url, headers=headers, json=body).status_code == 403
    assert enable(client, headers, user, enabled=False).is_success
    assert client.post(url, headers=headers, json=body).status_code == 409
    updated = {"requestId": member(client)["deletion"]["requestId"]}
    assert submit(client, headers, preview(client, headers), departments=[PURCHASE]).is_success
    assert client.post(url, headers=headers, json=updated).status_code == 409
    assert not member(client)["deletion"]["allowed"]


def test_missing_member_of_retained_department_and_audit_rollback(system, context, monkeypatch):
    _, client, feishu, headers = system
    assert submit(client, headers, preview(client, headers), departments=[PURCHASE]).is_success
    user = next(u for u in client.get("/api/identity/access").json()["users"] if u["name"] == "张采购")
    assert enable(client, headers, user).is_success
    feishu.members[PURCHASE] = []
    DirectorySyncService(context.engine, feishu).sync("schedule", "system")
    expired = client.get("/api/identity/users?query=张").json()["items"][0]
    assert expired["deletion"]["allowed"]
    url = f"/api/identity/users/{user['id']}/delete"
    body = {"requestId": expired["deletion"]["requestId"]}

    def fail(*args):
        raise SQLAlchemyError("audit failed")

    with monkeypatch.context() as patch:
        patch.setattr(audit_dao, "add", fail)
        assert client.post(url, headers=headers, json=body).status_code == 503
    assert client.get("/api/identity/users?query=张").json()["items"] == [expired]
    assert client.post(url, headers=headers, json=body).is_success
    assert client.get("/api/identity/users?directory_group=purchase").json()["total"] == 1
