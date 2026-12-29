"""业务端隔离的 HTTP 回归，使用隔离数据库与真实角色读取。"""

from datetime import UTC, datetime

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.modules.identity.dao import directory_preview_dao, user_dao
from backend.modules.identity.policy.page_policy import PAGE_CODES
from backend.modules.identity.policy.workspace_policy import request_line, workspace
from backend.tests.test_task import app_services as app_services
from backend.tests.test_task import approved as approved
from backend.tests.test_task import engine as engine
from backend.tests.test_task import ns as ns
from fastapi.testclient import TestClient


@pytest.mark.parametrize("role", ["purchaser", "purchase_manager", "viewer", "finance", "finance_manager"])
def test_matrix(role):
    assert workspace([role], [], PAGE_CODES)["pages"] == ["access"]
    for grants in [["trade"], ["ecommerce"], ["trade", "ecommerce"]]:
        scope = workspace([role], grants, PAGE_CODES)
        for line, pages in scope["pagesByLine"].items():
            assert ("match" in pages) == ("invoices" in pages) == role.startswith("finance")
            assert ("sync" in pages) == (len(grants) == 2)
            assert {"invoice-recovery", "writeback"} <= set(pages)
            for page in ("finance", "settlement"):
                assert (page in pages) == (line == "trade")
            assert ("ecommerce-finance" in pages) == (line == "ecommerce")
            assert "invoice-followup" in pages
        # 财务角色任一端授权即可导入海关回执，其他角色仍须双端授权。
        assert scope["canImportCustoms"] == (role.startswith("finance") or len(grants) == 2)
    assert workspace([role], "trade", PAGE_CODES)["accessLines"] == []
    assert workspace([role], ["trade"], [])["pages"] == []
    # 无业务端授权或无海关比对页面权限时，任何角色都不能导入。
    assert not workspace([role], [], PAGE_CODES)["canImportCustoms"]
    without_page = [page for page in PAGE_CODES if page != "customs-match"]
    assert not workspace([role], ["trade", "ecommerce"], without_page)["canImportCustoms"]


def test_task_invoice_upload_is_open_to_purchase_without_the_invoice_pool():
    upload = "/api/matching/invoice-files/upload"
    other_pages = [page for page in PAGE_CODES if page != "invoice-followup"]
    for role in ("purchaser", "purchase_manager"):
        scope = workspace([role], ["ecommerce"], PAGE_CODES)
        assert scope["canUploadTaskInvoices"] and not scope["canUseInvoicePool"]
        assert not {"match", "invoices"} & set(scope["pages"])
        user = {"kind": "feishu", "roles": [{"code": role}], **scope}
        assert request_line(user, "POST", upload, "ecommerce") == "ecommerce"
        for route, line in [
            (upload, "trade"),
            ("/api/matching/invoice-queue/query", "ecommerce"),
            ("/api/sync/lemon/invoices/refresh-details", "ecommerce"),
        ]:
            with pytest.raises(ApiError):
                request_line(user, "POST", route, line)
        # 须有业务端授权和开票跟进页面。
        assert not workspace([role], [], PAGE_CODES)["canUploadTaskInvoices"]
        assert not workspace([role], ["ecommerce"], other_pages)["canUploadTaskInvoices"]
    viewer = workspace(["viewer"], ["ecommerce"], PAGE_CODES)
    assert not viewer["canUploadTaskInvoices"]
    with pytest.raises(ApiError, match="上传发票文件"):
        request_line({"kind": "feishu", "roles": [], **viewer}, "POST", upload, "ecommerce")
    assert workspace(["finance"], ["trade"], PAGE_CODES)["canUploadTaskInvoices"]


def test_dual_requires_selection_and_checks_trade_only_routes():
    user = {
        "kind": "feishu",
        "roles": [{"code": "finance"}],
        **workspace(["finance"], ["trade", "ecommerce"], PAGE_CODES),
    }
    for line in [None, "all", "unknown"]:
        with pytest.raises(ApiError):
            request_line(user, "POST", "/api/task/recovery/export", line)
    assert request_line(user, "POST", "/api/task/recovery/export", "trade") == "trade"
    assert request_line(user, "POST", "/api/task/recovery/export", "ecommerce") == "ecommerce"
    assert request_line(user, "GET", "/api/writeback/tasks", "ecommerce") == "ecommerce"
    with pytest.raises(ApiError):
        request_line(user, "POST", "/api/source/vendor-bills/query", "ecommerce")
    query = "/api/review/ecommerce/query"
    with pytest.raises(ApiError):
        request_line(user, "POST", query, "trade")
    assert request_line(user, "POST", query, "ecommerce") == "ecommerce"
    file = "/api/settlement/batches/{batch_id}/package"
    assert request_line(user, "GET", file, None) == "trade"
    with pytest.raises(ApiError):
        request_line(user, "GET", file, "ecommerce")
    with pytest.raises(ApiError):
        request_line(user, "GET", "/api/settlement/batches/{batch_id}", None)
    with pytest.raises(ApiError):
        request_line({**user, **workspace(["finance"], ["ecommerce"], PAGE_CODES)}, "GET", file, None)
    assert workspace(["admin"], [], PAGE_CODES)["accessLines"] == ["trade", "ecommerce"]


def test_isolation_through_session_and_real_task(context, engine, approved):
    app = create_app(context.settings, context.ns, engine)
    now = datetime.now(UTC).replace(tzinfo=None)
    with engine.begin() as connection:
        pk, _, _ = user_dao.save(
            connection,
            {
                "user_id": "scoped",
                "open_id": "open-scoped",
                "union_id": None,
                "name": "隔离测试",
                "avatar_url": None,
                "active": True,
                "inactive_reason": None,
            },
            now,
        )
        directory_preview_dao.replace_users(connection, ["scoped"], "user:admin", now)
        user_dao.replace_roles(connection, pk, ["purchaser"], True, "user:admin", now)
        user_dao.set_business_lines(connection, pk, ["trade"], 0, now)
        user_dao.set_enabled(connection, pk, True, now)
    with TestClient(app) as client:
        client.headers["Origin"] = context.settings.origin
        token = app.state.identity.issue("user:fs:scoped")
        admin = app.state.identity.issue(f"user:{context.settings.admin_user}")
        client.cookies.set("ns_session", token)
        assert client.get("/api/session").json()["user"]["pages"] == []
        task_id = approved["id"]
        detail = f"/api/tasks/{task_id}"
        assert client.get(detail).status_code == 403
        endpoint = f"/api/identity/users/{pk}/access"

        def grant(lines, role="purchaser"):
            client.cookies.set("ns_session", admin)
            current = client.get(endpoint).json()
            body = {
                "enabled": True,
                "roles": [role],
                "customRoles": True,
                "accessLines": lines,
                "accessRevision": current["accessRevision"],
                "version": current["preview"]["version"],
            }
            saved = client.put(endpoint, json=body)
            assert saved.status_code == 200, saved.text
            assert client.put(endpoint, json=body).status_code == 409
            assert client.get(endpoint).json()["business"]["businessLines"] == ["trade"]
            client.cookies.set("ns_session", token)

        grant(["ecommerce"])
        assert client.get(detail).status_code == 403
        assert client.get(detail, headers={"X-Business-Line": "trade"}).status_code == 403
        assert client.get(f"/api/task/supplier-tasks/{task_id}").status_code == 403
        assert client.get("/api/matching/invoice-totals").status_code == 403
        for path, body in [
            (f"/api/task/{task_id}/contracts/archive", {}),
            ("/api/tasks/notification/record-batch", {"taskIds": [str(task_id)]}),
            ("/api/task/supplier-groups/profiles/query", {"businessLine": "all"}),
            ("/api/tasks/board/query", {"businessLine": "trade"}),
            ("/api/task/board/query", {"businessLine": "all"}),
            ("/api/task/recovery/export", {}),
            ("/api/review/customs-receipts/query", {"businessLine": "trade"}),
            ("/api/review/customs-receipts/rematch", {}),
            ("/api/review/customs-receipts/import", {}),
            ("/api/source/suppliers/trade/save", {"name": "不允许保存", "revision": 0}),
        ]:
            result = client.post(path, json=body)
            assert result.status_code == 403, (path, result.text)
        assert client.post("/api/task/board/query", json={"businessLine": "ecommerce"}).json()["total"] == 0
        board = client.post("/api/matching/workbench/query", json={})
        assert board.status_code == 200, board.text
        assert board.json()["items"] == [] and board.json()["queue"] is None
        assert "CD870" not in client.post("/api/matching/workbench/export", json={}).text
        assert all(node["key"] != "documents" for node in board.json()["nodes"]["nodes"])
        assert "归档" not in str(board.json()["kpis"])
        app.state.identity.require_upload_access("user:fs:scoped", "ecommerce")
        grant(["trade", "ecommerce"])
        assert (
            client.get("/api/sync/lemon/invoices/accounts", headers={"X-Business-Line": "trade"}).status_code
            == 403
        )
        assert client.get(detail).status_code == 403
        assert client.get(detail, headers={"X-Business-Line": "ecommerce"}).status_code == 403
        assert client.get(detail, headers={"X-Business-Line": "trade"}).status_code == 200
        grant(["trade"])
        with pytest.raises(ApiError, match="回签权限"):
            app.state.identity.require_upload_access("user:fs:scoped", "ecommerce")
        assert client.get(detail).status_code == 200
        assert client.post("/api/task/board/query", json={"businessLine": "trade"}).json()["total"] == 1
        assert client.get("/api/review/customs-receipts/imports").status_code == 403
        for role, line in (("finance_manager", "trade"), ("finance", "ecommerce")):
            grant([line], role)
            assert client.get("/api/session").json()["user"]["canImportCustoms"] is True
            assert client.get("/api/review/customs-receipts/imports").json() == {"items": []}
            assert client.get("/api/review/customs-receipts/import-history").status_code == 200
            # 权限已放行，空请求体由参数校验拒绝（400）；重新匹配影响两端，仍不放开。
            assert client.post("/api/review/customs-receipts/import", json={}).status_code == 400
            assert client.post("/api/review/customs-receipts/rematch", json={}).status_code == 403
            # 进项发票页的账套筛选随共享发票池放行，同步配置仍仅管理员可读。
            assert client.get("/api/sync/lemon/invoices/accounts").json() == {"items": []}
            assert client.get("/api/sync/lemon/invoices/configuration").status_code == 403
        assert client.get("/api/matching/invoice-totals").status_code == 200
        assert client.get(detail).status_code == 403
        grant([], "finance")
        assert client.get("/api/matching/invoice-totals").status_code == 403
        assert not context.ns.writes


def test_migration_requires_explicit_grant_and_preserves_existing_duty(tmp_path):
    from alembic import command
    from backend.core.database import make_engine
    from backend.manage import SCHEMA_INI, _config
    from sqlalchemy import text

    url = f"sqlite:///{tmp_path / 'workspace.sqlite'}"
    config = _config(SCHEMA_INI, url)
    command.upgrade(config, "0084_source_logistics_checks")
    engine = make_engine(url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO identity_users (user_id,name,active,enabled,business_lines,synced_at) "
                    "VALUES ('old','原用户',1,1,:lines,CURRENT_TIMESTAMP)"
                ),
                {"lines": '["trade"]'},
            )
        command.upgrade(config, "head")
        with engine.begin() as connection:
            user = user_dao.by_user_id(connection, "old")
            assert user["business_lines"] == ["trade"] and user["enabled"]
            assert user["access_lines"] == [] and user["access_revision"] == 0
            user_dao.set_access_lines(connection, user["id"], ["ecommerce"], datetime.now(UTC))
        with pytest.raises(RuntimeError, match="已有业务授权"):
            command.downgrade(config, "0084_source_logistics_checks")
    finally:
        engine.dispose()


def test_ecommerce_workbench_and_contracts_are_confined_to_selected_line(context):
    from backend.modules.task.dto.task_dto import TaskBoardQuery
    from backend.tests.review.test_ecommerce_supplier_orders import approve_two

    board, groups = approve_two(context.engine)
    anchor = int(board.browse(TaskBoardQuery(groupBy="supplier", businessLine="ecommerce")).items[0].task.id)
    detail = groups.detail(anchor)
    url = f"/api/task/{anchor}/contracts/archive"
    body = {"grouped": True, "scopeRevision": detail.scopeRevision}
    app = create_app(context.settings, context.ns, context.engine)
    with TestClient(app) as client:
        client.headers["Origin"] = context.settings.origin
        client.cookies.set("ns_session", app.state.identity.issue(f"user:{context.settings.admin_user}"))
        client.headers["X-Business-Line"] = "trade"
        assert client.post(url, json=body).status_code == 403
        trade = client.post("/api/matching/workbench/query", json={}).json()
        assert trade["total"] == 0 and not trade["suppliers"]
        client.headers["X-Business-Line"] = "ecommerce"
        response = client.post("/api/matching/workbench/query", json={})
        assert response.status_code == 200, response.text
        ecommerce = response.json()
        assert ecommerce["total"] > 0 and ecommerce["funnel"] is None
        assert str(anchor) in {row["targetId"] for row in ecommerce["items"]}
        assert all(month["invoiceCount"] is None for month in ecommerce["monthly"])
        assert client.post(url, json=body).status_code == 200
