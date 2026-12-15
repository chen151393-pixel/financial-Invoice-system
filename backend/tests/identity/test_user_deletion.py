"""使用本地飞书替身验证人员删除权限、历史追溯和再次同步。"""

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


def test_all_member_statuses_are_deletable_by_admin_and_version_is_rechecked(system, context):
    app, client, feishu, headers = system
    assert submit(
        client, headers, preview(client, headers), departments=[FINANCE], users=["u-zhang"]
    ).is_success
    user = member(client)
    url = f"/api/identity/users/{user['id']}/delete"
    users = client.get("/api/identity/access").json()["users"]
    assert {u["inactiveReason"] for u in users} == {"尚未启用", "已离职"}
    assert all(u["deletion"]["allowed"] for u in users)
    wang = next(u for u in users if u["name"] == "王财务")
    assert enable(client, headers, wang, roles=["finance"]).is_success
    assert client.put(
        "/api/identity/role-pages/finance", headers=headers, json={"pages": ["access"], "revision": 0}
    ).is_success
    signed, _, _ = feishu_login(app, context.settings, feishu, "u-wang")
    response = signed.get("/api/identity/users")
    assert response.is_success and all(row["deletion"] is None for row in response.json()["items"])
    assert submit(client, headers, preview(client, headers), departments=[FINANCE]).is_success
    body = {"requestId": member(client)["deletion"]["requestId"]}
    assert signed.post(url, headers=headers, json=body).status_code == 403
    assert enable(client, headers, user, enabled=False).is_success
    assert client.post(url, headers=headers, json=body).status_code == 409
    updated = {"requestId": member(client)["deletion"]["requestId"]}
    assert submit(client, headers, preview(client, headers), departments=[PURCHASE]).is_success
    assert client.post(url, headers=headers, json=updated).status_code == 409
    latest = {"requestId": member(client)["deletion"]["requestId"]}
    assert client.post(url, headers=headers, json=latest).is_success


def test_feishu_admin_can_delete_another_admin_but_not_current_account(system, context):
    app, client, feishu, headers = system
    selection = {"departmentIds": [PURCHASE], "userIds": ["u-zhang", "u-wang"]}
    assert submit(
        client, headers, preview(client, headers), selection["departmentIds"], selection["userIds"]
    ).is_success
    users = {u["name"]: u for u in client.get("/api/identity/users").json()["items"]}
    zhang, wang = users["张采购"], users["王财务"]
    for user in (zhang, wang):
        assert enable(client, headers, user, roles=["admin"]).is_success
    operator, _, _ = feishu_login(app, context.settings, feishu, "u-wang")
    deleted_session, _, _ = feishu_login(app, context.settings, feishu, "u-zhang")
    rows = {u["name"]: u for u in operator.get("/api/identity/users").json()["items"]}
    assert rows["王财务"]["deletion"] == {
        "allowed": False,
        "reason": "不能删除当前登录账号",
        "requestId": None,
    }
    assert (
        operator.post(
            f"/api/identity/users/{wang['id']}/delete", headers=headers, json={"requestId": "a" * 64}
        ).status_code
        == 409
    )
    assert rows["张采购"]["active"]
    assert operator.post(
        f"/api/identity/users/{zhang['id']}/delete",
        headers=headers,
        json={"requestId": rows["张采购"]["deletion"]["requestId"]},
    ).is_success

    DirectorySyncService(context.engine, feishu).sync("schedule", "system")
    assert client.get("/api/identity/users?query=张").json()["total"] == 0
    pid = preview(operator, headers)
    plan = operator.post(f"/api/identity/directory/previews/{pid}/plan", headers=headers, json=selection)
    assert plan.json()["restoredNames"] == ["张采购"]
    assert submit(operator, headers, pid, selection["departmentIds"], selection["userIds"]).is_success
    assert enable(operator, headers, zhang, roles=["admin"]).is_success
    # 即使原浏览器在删除期间没有发出请求，重新授权后也必须重新登录。
    assert deleted_session.get("/api/session").status_code == 401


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
