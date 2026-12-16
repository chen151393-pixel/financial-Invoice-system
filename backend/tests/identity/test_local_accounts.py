"""正式账号密码入口、授权、撤权、重置和飞书同步互不干扰。"""

from datetime import UTC, datetime, timedelta

import pytest
from backend.app import create_app
from backend.modules.identity.entity import audit, users
from backend.modules.identity.public import actor_names
from backend.modules.identity.service.directory_snapshot import persist
from backend.tests.identity.test_feishu_login import FakeFeishu
from fastapi.testclient import TestClient
from sqlalchemy import select, update

ACCOUNTS = "/api/identity/local-accounts"
INITIAL_PASSWORD = "initial-account-1234"
RESET_PASSWORD = "different-pass-567"
BODY = {
    "name": "电商测试员",
    "username": "Ec.Buyer",
    "role": "purchaser",
    "accessLines": ["ecommerce"],
    "password": INITIAL_PASSWORD,
    "confirmation": INITIAL_PASSWORD,
}


@pytest.fixture
def system(context):
    app = create_app(context.settings, context.ns, context.engine, feishu=FakeFeishu())
    with TestClient(app, base_url=context.settings.origin) as admin:
        admin.headers["Origin"] = context.settings.origin
        admin.cookies.set("ns_session", app.state.identity.issue("user:" + context.settings.admin_user))
        client = TestClient(
            app, base_url=context.settings.origin, headers={"Origin": context.settings.origin}
        )
        try:
            yield app, admin, client
        finally:
            client.close()


def create(admin, **changes):
    result = admin.post(ACCOUNTS, json={**BODY, **changes})
    assert result.status_code == 201, result.text
    assert result.headers["cache-control"] == "no-store"
    saved = result.json()
    assert set(saved) == {"id", "username"}
    return saved


def sign_in(client, account, password=INITIAL_PASSWORD, new_password=None):
    body = {"username": account["username"], "password": password}
    if new_password is not None:
        body.update(newPassword=new_password, confirmation=new_password)
    return client.post("/api/session", json=body)


def test_local_lifecycle_and_sync(system, context):
    app, admin, client = system
    assert client.post(ACCOUNTS, json=BODY).status_code == 401
    invalid = admin.post(ACCOUNTS, json={**BODY, "username": "电商test"})
    assert invalid.status_code == 400
    assert "用户名须为 3–48 个字符，以英文字母开头" in invalid.json()["error"]
    assert (
        admin.post(ACCOUNTS, json={**BODY, "password": "short", "confirmation": "short"}).status_code == 400
    )
    assert admin.post(ACCOUNTS, json={**BODY, "confirmation": "not-the-same-password"}).status_code == 400
    account = create(admin)
    pk = account["id"]
    assert client.get("/api/session/options").json() == {"feishu": True, "password": True, "local": True}
    assert admin.post(ACCOUNTS, json={**BODY, "username": "EC.BUYER"}).status_code == 409
    assert admin.post(ACCOUNTS, json={**BODY, "username": "admin"}).status_code == 409
    assert admin.post(ACCOUNTS, json={**BODY, "role": "root"}).status_code == 400
    assert (
        admin.post(ACCOUNTS, json={**BODY, "username": "xxx", "accessLines": ["trade", "trade"]}).status_code
        == 400
    )
    assert sign_in(client, account, new_password="short").status_code == 400
    assert client.get("/api/session").status_code == 401
    assert sign_in(client, account).status_code == 200
    password = "only-for-test-1234"
    assert sign_in(client, account, new_password=password).status_code == 200
    assert sign_in(client, account).status_code == 401
    first = client.cookies.get("ns_session")
    user = client.get("/api/session").json()["user"]
    assert user["kind"] == "local" and user["accessLines"] == ["ecommerce"] and "match" not in user["pages"]
    assert client.post(ACCOUNTS, json=BODY).status_code == 403
    assert client.post("/api/task/board/query", json={"businessLine": "trade"}).status_code == 403
    assert client.post("/api/task/board/query", json={"businessLine": "ecommerce"}).status_code == 200
    actor = app.state.identity.owner(session_token=first)
    assert actor.startswith("user:local:")
    with context.engine.begin() as conn:
        assert actor_names(conn, [actor])[actor] == BODY["name"]
        result = persist(
            conn,
            {"departments": [], "members": {}},
            {"departmentIds": [], "userIds": []},
            datetime.now(UTC).replace(tzinfo=None),
        )
        assert result["users_deactivated"] == 0
        stored = conn.scalar(select(users.c.password_digest).where(users.c.id == pk))
        assert stored.startswith("pbkdf2-") and password not in stored
        events = str(conn.execute(select(audit.c.detail)).all())
        assert password not in events and INITIAL_PASSWORD not in events and stored not in events
    assert client.get("/api/session").status_code == 200
    listing = admin.get("/api/identity/users", params={"directory_group": "local", "query": "EC.Buyer"})
    row = listing.json()["items"][0]
    assert row["active"] and row["localUsername"] == "ec.buyer" and "digest" not in listing.text
    assert admin.get("/api/identity/users?directory_group=all").json()["total"] == 1
    reset = f"{ACCOUNTS}/{pk}/reset-password"
    reset_body = {
        "revision": row["resetRevision"],
        "password": RESET_PASSWORD,
        "confirmation": RESET_PASSWORD,
    }
    replacement = admin.post(reset, json=reset_body)
    assert replacement.status_code == 200 and replacement.json() == account
    assert admin.post(reset, json=reset_body).status_code == 409
    assert client.get("/api/session").status_code == 401
    assert client.post("/api/session", json={"username": "ec.buyer", "password": password}).status_code == 401
    assert sign_in(client, account, password=RESET_PASSWORD).status_code == 200
    url = f"/api/identity/users/{pk}/access"
    data = admin.get(url).json()
    body = {
        "enabled": False,
        "roles": ["purchaser"],
        "customRoles": True,
        "version": data["preview"]["version"],
    }
    assert admin.put(url, json=body).status_code == 200
    assert (
        admin.put(
            url, json={**body, "enabled": True, "version": admin.get(url).json()["preview"]["version"]}
        ).status_code
        == 200
    )
    assert client.get("/api/session").status_code == 401
    assert (
        client.post(
            "/api/session", json={"username": "EC.Buyer", "password": "different-pass-567"}
        ).status_code
        == 200
    )
    item = admin.get("/api/identity/users?directory_group=local").json()["items"][0]
    assert (
        admin.post(
            f"/api/identity/users/{pk}/delete", json={"requestId": item["deletion"]["requestId"]}
        ).status_code
        == 200
    )
    assert client.get("/api/session").status_code == 401
    assert admin.post(ACCOUNTS, json=BODY).status_code == 409
    assert not context.ns.writes


@pytest.mark.parametrize(
    "role,lines,pool", [("finance", ["trade"], True), ("purchaser", [], False), ("admin", [], True)]
)
def test_views(system, role, lines, pool):
    _, admin, client = system
    account = create(admin, role=role, accessLines=lines)
    assert sign_in(client, account).status_code == 200
    user = client.get("/api/session").json()["user"]
    assert user["canUseInvoicePool"] is pool
    assert user["accessLines"] == (["trade", "ecommerce"] if role == "admin" else lines)
    if role == "admin":
        assert (
            client.post(
                f"{ACCOUNTS}/{account['id']}/reset-password",
                json={"revision": 1, "password": RESET_PASSWORD, "confirmation": RESET_PASSWORD},
            ).status_code
            == 403
        )
    elif not lines:
        assert not user["pages"]


def test_expired_temporary_and_disabled_emergency(system, context):
    app, admin, client = system
    first = create(admin)
    with context.engine.begin() as conn:
        conn.execute(
            update(users)
            .where(users.c.id == first["id"])
            .values(temporary_until=datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=1))
        )
    assert sign_in(client, first, new_password=RESET_PASSWORD).status_code == 401
    app.state.identity.settings.admin_password_login = False
    second = create(admin, username="second")
    assert sign_in(client, second).status_code == 200


def test_stale_tab_cannot_submit_under_a_different_account(system):
    _, admin, client = system
    account = create(admin)
    assert sign_in(client, account).status_code == 200
    response = client.get("/api/session")
    assert response.headers["cache-control"] == "no-store"
    expected = response.headers["x-session-context"]
    assert expected != client.cookies.get("ns_session")
    body = {**BODY, "username": "must.not.exist"}
    assert admin.post(ACCOUNTS, json=body, headers={"X-Session-Context": expected}).status_code == 401
    assert admin.get("/api/identity/users?directory_group=local").json()["total"] == 1
    assert admin.get("/api/session").status_code == 200
    assert client.get("/api/session", headers={"X-Session-Context": expected}).status_code == 200
