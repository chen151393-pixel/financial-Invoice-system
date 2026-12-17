"""绎色和绎视的回执在双端共用，按唯一来源分流，未核实前两端均不可审核。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.modules.review.dto.customs_receipt_dto import CustomsReceiptQuery, CustomsRematchRequest
from backend.modules.review.service.customs_approval_service import CustomsApprovalService
from backend.tests.test_customs_approval import body
from backend.tests.test_customs_origins import import_rows, logistics, service
from backend.tests.test_customs_receipts import row, xlsx
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import bundle, customs, purchase, save
from backend.tests.test_source_storage import ns as ns
from fastapi.testclient import TestClient
from sqlalchemy import text

pytestmark = pytest.mark.parametrize(
    "title", ["上海绎色数码科技有限公司", "上海绎视数码科技有限公司"], ids=["yise", "yishi"]
)
LINES = ("trade", "ecommerce")


def test_import_same_workbook_from_both_workspaces(context, tmp_path, monkeypatch, title):
    monkeypatch.setattr(
        "backend.modules.sync.service.lemon_account_service.LemonAccountService.receipt_titles",
        lambda self: [
            {"id": "100", "name": title},
            {"id": "101", "name": "上海毅烁供应链管理有限公司"},
            {"id": "102", "name": "上海毅鑫实业有限公司"},
        ],
    )
    context.settings.customs_import_root = tmp_path / "uploads"
    app = create_app(context.settings, context.ns, context.engine)
    client = TestClient(app)
    client.headers["Origin"] = context.settings.origin
    login = client.post(
        "/api/session", json={"username": "admin", "password": context.settings.admin_password}
    )
    assert login.status_code == 200
    api = "/api/review/customs-receipts"
    workbook = xlsx([row("WAIT001", "01", "相纸", "张", 10)])
    ids = set()
    for line in LINES:
        client.headers["X-Business-Line"] = line
        options = client.get(f"{api}/titles").json()["items"]
        assert {item["id"] for item in options} == {"100", "102" if line == "trade" else "101"}
        response = client.post(
            f"{api}/import", json={"titleId": "100", "filename": "回执.xlsx", "content": workbook}
        )
        assert response.status_code == 202
        app.state.customs_import_worker.run_once()
        job = client.get(f"{api}/imports").json()["items"][0]
        assert job["status"] == "completed"
        assert job["result"]["declarations"][0]["statusLabel"] == "来源待核实"
        page = client.post(
            f"{api}/query", json={"businessLine": line, "titleId": "100", "status": "ns_missing"}
        ).json()
        assert page["total"] == page["counts"]["nsMissing"] == 1
        item = page["items"][0]
        ids.add(item["id"])
        assert item["revision"] == 1 and item["titleName"] == title
        assert item["sourceSystem"] == "unresolved" and item["businessLine"] == ""
        assert item["statusLabel"] == item["groups"][0]["label"] == "来源待核实"
        assert item["approval"]["label"] == "待核实" and not item["approval"]["allowed"]
        for method in ("manual", "auto"):
            request = {"method": method, "items": [{"id": item["id"], "token": item["approval"]["token"]}]}
            assert client.post(f"{api}/approve-batch", json=request).status_code == 403
    assert len(ids) == 1
    with context.engine.connect() as connection:
        assert connection.scalar(text("SELECT COUNT(*) FROM review_customs_approvals")) == 0


def test_shared_title_routes_each_number_by_current_source(schema_engine, ns, title):
    save(ns, schema_engine, bundle([purchase()], [customs("870")]))
    receipts = service(schema_engine)
    receipts.title_reader = lambda: [{"id": "100", "name": title.replace("上海", "上海　 ")}]
    import_rows(
        receipts, [row("REAL870", "01", "墨水", "个", 10, total=15), row("LOG001", "01", "相纸", "张", 10)]
    )
    trade, ecommerce = (CustomsReceiptQuery(businessLine=line) for line in LINES)
    assert receipts.browse(trade).total == 2
    pending = receipts.browse(ecommerce).items[0]
    assert pending.declarationNo == "LOG001" and pending.approvalProgress is None
    logistics(schema_engine)
    receipts.rematch(CustomsRematchRequest(ids=[pending.id]), "admin")
    approval = CustomsApprovalService(
        schema_engine, None, origin_reader=receipts.origin_reader, logistics_reader=receipts.logistics_reader
    )
    for query, number, other in ((trade, "REAL870", "ecommerce"), (ecommerce, "LOG001", "trade")):
        page = receipts.browse(query)
        assert page.total == page.counts.receipts == 1 and page.counts.nsMissing == 0
        item = page.items[0]
        assert item.declarationNo == number and item.businessLine == query.businessLine
        assert item.approval.allowed
        with pytest.raises(ApiError) as denied:
            approval.approve_batch(body(item), "admin", business_line=other)
        assert denied.value.status == 403
    assert receipts.browse(CustomsReceiptQuery()).total == 2


def test_conflict_hides_old_approval_and_blocks_stale_submission(schema_engine, ns, title):
    save(ns, schema_engine, bundle([purchase()], [customs("870")]))
    receipts = service(schema_engine)
    receipts.title_reader = lambda: [{"id": "100", "name": title}]
    import_rows(
        receipts,
        [
            row("REAL870", "01", "墨水", "个", 10, total=15),
            row("REAL870", "02", "清洗液", "个", 10, total=15),
        ],
    )
    approval = CustomsApprovalService(schema_engine, None, origin_reader=receipts.origin_reader)
    original = receipts.browse(CustomsReceiptQuery(businessLine="trade")).items[0]
    request = body(original)
    barrier = Barrier(2)

    def submit():
        barrier.wait(timeout=10)
        return approval.approve_batch(request, "admin", business_line="trade")

    if schema_engine.dialect.name == "mysql":
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: submit(), range(2)))
        assert all(result.approved for result in results)
    else:
        assert approval.approve_batch(request, "admin", business_line="trade").approved
    # 在后台重算前制造跨系统重号，实时列表与筛选都必须停止沿用旧结论。
    logistics(schema_engine, "REAL870")
    for line in LINES:
        query = CustomsReceiptQuery(businessLine=line, status="ns_missing")
        page = receipts.browse(query)
        assert page.total == page.counts.nsMissing == 1
        assert page.counts.approved == page.counts.matched == 0
        assert receipts.browse(query.model_copy(update={"status": "matched"})).total == 0
        item = page.items[0]
        assert item.id == original.id and item.sourceSystem == "ambiguous"
        assert item.statusLabel == item.groups[0].label == "来源待核实"
        assert not item.approval.allowed and not item.approval.autoAllowed and not item.approval.approved
        assert not item.approval.approvedBy and item.approvalProgress is None
        with pytest.raises(ApiError) as denied:
            approval.approve_batch(request, "admin", business_line=line)
        assert denied.value.status == 403
    assert not approval.approve_batch(request, "admin").approved
    with schema_engine.connect() as connection:
        assert connection.scalar(text("SELECT COUNT(*) FROM review_customs_approvals")) == 1
        assert connection.scalar(text("SELECT COUNT(*) FROM task_tasks")) == 0
