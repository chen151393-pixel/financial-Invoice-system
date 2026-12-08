"""真实 HTTP 入口使用假柠檬云，验证授权选项及必选抬头边界。"""

from dataclasses import replace

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.modules.sync.dao import lemon_binding_dao
from backend.tests.sync.test_lemon_invoices import make_services
from backend.tests.test_customs_receipts import row, xlsx
from backend.tests.test_lemon_binding import login
from fastapi.testclient import TestClient


def test_titles_reuse_shared_binding_without_switching_account(context, tmp_path):
    settings = replace(
        context.settings,
        origin="https://invoice.example",
        lemon_app_id="12345",
        lemon_app_secret="secret",
        customs_import_root=tmp_path / "customs-uploads",
        lemon_redirect_uri="https://invoice.example/api/lemon/oauth/callback",
    )
    accounts, _, upstream, _ = make_services(context.engine, settings)
    upstream.professional_accounts = lambda token: [{"asid": "9", "name": "专业账套"}]

    # 业务只读选项无须提升同步配置管理权限；管理接口本身仍拒绝非管理员。
    def denied(owner):
        raise ApiError(403, "需要管理员")

    accounts.binding._authorize_admin = denied
    assert accounts.receipt_titles() == [
        {"id": "9", "name": "专业账套"},
        {"id": "7", "name": "测试账套"},
        {"id": "8", "name": "另一账套"},
    ]
    with pytest.raises(ApiError, match="需要管理员"):
        accounts.query("user:finance")
    with context.engine.connect() as connection:
        assert lemon_binding_dao.get(connection, accounts.binding.system_scope())["selected_asid"] == "7"
    app = create_app(
        settings, context.ns, context.engine, lemon=accounts.binding.client, lemon_invoices=upstream
    )
    # 不启动后台线程，作业由下方显式消费，避免轮询消费者与断言竞争。
    client = TestClient(app, base_url=settings.origin)
    try:
        client.headers["Origin"] = settings.origin
        path = "/api/review/customs-receipts"
        assert client.get(path + "/titles").status_code == 401
        login(client, settings)
        options = client.get(path + "/titles?search=专业").json()
        assert options == {"items": [{"id": "9", "name": "专业账套"}]}
        body = {"filename": "回执.xlsx", "content": xlsx([row("REAL001", "01", "相纸", "张", 10)])}
        for title in ("", "999"):
            assert client.post(path + "/import", json={**body, "titleId": title}).status_code == 422
        response = client.post(path + "/import", json={**body, "titleId": "9"})
        assert response.status_code == 202, response.text
        assert response.json()["titleName"] == "专业账套"
        app.state.customs_import_worker.run_once()
        page = client.post(path + "/query", json={"titleId": "9"}).json()
        assert page["counts"]["receipts"] == 1 and page["items"][0]["titleName"] == "专业账套"
    finally:
        client.close()
