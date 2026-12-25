"""外贸、电商两端的财务主管与采购主管，用真实登录和 HTTP 接口接力走完整条业务流程。

SQLite 与隔离 MySQL 各执行一遍。NS、企业微信和合同下载使用假实现，不触发真实外部写入。
"""

import base64
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from backend.app import create_app
from backend.core.errors import ApiError
from backend.core.names import normalize_name
from backend.modules.identity.policy.page_policy import PAGE_CODES, default_pages
from backend.modules.identity.policy.workspace_policy import request_line, workspace
from backend.tests.invoice_files import invoice, workbook
from backend.tests.review.test_logistics_customs_match import insert_source
from backend.tests.review.test_logistics_customs_match import row as logistics_row
from backend.tests.test_customs_receipts import row, xlsx
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import bundle, customs, purchase, rows, save
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_task import FakeContracts, FakeWecom
from backend.tests.test_writeback_execute import response
from backend.tests.test_writeback_prepare import result
from fastapi.testclient import TestClient
from sqlalchemy import text

TITLES = [
    {"id": "100", "name": "上海毅鑫实业有限公司"},
    {"id": "101", "name": "上海毅烁供应链管理有限公司"},
]
TITLE = {"trade": "100", "ecommerce": "101"}
OTHER = {"trade": "ecommerce", "ecommerce": "trade"}
PURCHASE_PAGES = ["workbench", "invoice-recovery", "invoice-followup", "supplier-profiles", "writeback"]
FINANCE_PAGES = {
    "trade": [page for page in PAGE_CODES if page not in ("access", "sync", "ecommerce-finance")],
    "ecommerce": [page for page in PAGE_CODES if page not in ("access", "sync", "finance", "settlement")],
}
# 采购主管不得执行的财务操作：海关、双端财务审核、发票导入、比对和结汇。
FINANCE_ONLY = [
    ("POST", "/api/review/customs-receipts/query"),
    ("POST", "/api/review/customs-receipts/import"),
    ("POST", "/api/review/customs-receipts/approve-batch"),
    ("POST", "/api/review/declarations/query"),
    ("POST", "/api/review/declarations/1/approve"),
    ("POST", "/api/review/ecommerce/query"),
    ("POST", "/api/review/ecommerce/declarations/1/approve"),
    ("POST", "/api/invoices/import/confirm"),
    ("POST", "/api/matching/invoice-queue/query"),
    ("POST", f"/api/matching/groups/{uuid4()}/confirm"),
    ("POST", "/api/settlement/batches"),
]
# 两个主管都不是系统管理员。
ADMIN_ONLY = [
    ("GET", "/api/identity/access"),
    ("GET", "/api/identity/role-pages"),
    ("POST", "/api/identity/local-accounts"),
    ("POST", "/api/review/customs-receipts/rematch"),
]


class FakeNs:
    """只实现本流程用到的账单查询与回写；记录每次写入供断言。"""

    def __init__(self, base):
        self.settings = base.settings
        self.answer, self.writes = None, []

    def validate(self, *args):
        return None

    def vendor_bill_query(self, criteria):
        assert criteria == self.answer["query"]
        return deepcopy(self.answer)

    def vendor_bill_writeback(self, payload):
        self.writes.append(deepcopy(payload))
        return response(payload)


class Person:
    def __init__(self, app, admin, role, line):
        self.line = line
        username = f"{role.replace('_', '-')}-{line}"
        initial, password = "initial-account-1234", "only-for-test-1234"
        body = {
            "name": f"{line}-{role}",
            "username": username,
            "role": role,
            "accessLines": [line],
            "password": initial,
            "confirmation": initial,
        }
        created = admin.post("/api/identity/local-accounts", json=body)
        assert created.status_code == 201, created.text
        self.client = TestClient(app, base_url=admin.base_url, headers=dict(Origin=admin.headers["Origin"]))
        login = {"username": username, "password": initial, "newPassword": password, "confirmation": password}
        signed = self.client.post("/api/session", json=login)
        assert signed.status_code == 200, signed.text
        self.client.headers["X-Business-Line"] = line

    @property
    def user(self):
        return self.client.get("/api/session").json()["user"]

    def call(self, method, path, body=None, status=200, line=None):
        headers = {"X-Business-Line": line} if line else None
        found = self.client.request(method, path, json=body if method != "GET" else None, headers=headers)
        assert found.status_code == status, (method, path, found.status_code, found.text)
        return found.json()

    def get(self, path, **options):
        return self.call("GET", path, **options)

    def post(self, path, body=None, **options):
        return self.call("POST", path, body or {}, **options)


@pytest.fixture
def system(context, schema_engine, ns, tmp_path, monkeypatch):
    monkeypatch.setattr(
        "backend.modules.sync.service.lemon_account_service.LemonAccountService.receipt_titles",
        lambda self: TITLES,
    )
    contracts = FakeContracts()
    monkeypatch.setattr("backend.app.SourceContracts", lambda *args: contracts)
    share = tmp_path / "share"
    share.mkdir()
    settings = replace(
        context.settings,
        account=ns.settings.account,
        subpo_archive_root=share,
        ecommerce_archive_root=share,
        customs_import_root=tmp_path / "customs",
        signed_upload_root=tmp_path / "signed",
        logistics_base_url="https://logistics.example.invalid",
        write_enabled=True,
        vendor_bill_writeback_script="9",
        writeback_vendor_allowlist=("77",),
    )
    fake = FakeNs(ns)
    # 不启动 lifespan：后台消费者由各步骤显式执行，结果可重复。
    app = create_app(settings, fake, schema_engine, wecom=FakeWecom())
    admin = TestClient(app, base_url=settings.origin, headers={"Origin": settings.origin})
    admin.cookies.set("ns_session", app.state.identity.issue("user:" + settings.admin_user))
    people = {
        (role, line): Person(app, admin, role, line)
        for role in ("finance_manager", "purchase_manager")
        for line in ("trade", "ecommerce")
    }
    yield SimpleNamespace(app=app, engine=schema_engine, ns=ns, fake=fake, people=people, admin=admin)
    for person in people.values():
        person.client.close()
    admin.close()


def team(system, line):
    return system.people["finance_manager", line], system.people["purchase_manager", line]


def import_receipt(system, finance, receipt_rows):
    """财务主管自行导入本端回执，后台处理后只有本人看到进度。"""
    root, line = "/api/review/customs-receipts", finance.line
    assert finance.user["canImportCustoms"] is True
    options = {item["id"] for item in finance.get(f"{root}/titles")["items"]}
    assert options == {TITLE[line]}
    body = {"filename": "回执.xlsx", "content": xlsx(receipt_rows)}
    denied = finance.post(f"{root}/import", {**body, "titleId": TITLE[OTHER[line]]}, status=403)
    assert "不属于当前业务端" in denied["error"]
    finance.post(f"{root}/import", {**body, "titleId": TITLE[line]}, status=202)
    system.app.state.customs_import_worker.run_once()
    (job,) = finance.get(f"{root}/imports")["items"]
    assert job["status"] == "completed", job
    assert finance.get(f"{root}/import-history?page=1&pageSize=1")["total"] == 1
    assert system.people["finance_manager", OTHER[line]].get(f"{root}/imports")["items"] == []


def approve_customs(finance):
    root = "/api/review/customs-receipts"
    (item,) = finance.post(f"{root}/query", {"businessLine": finance.line})["items"]
    assert item["approval"]["allowed"], item["approval"]
    approved = finance.post(
        f"{root}/approve-batch",
        {
            "method": "manual",
            "note": "已核对",
            "items": [{"id": item["id"], "token": item["approval"]["token"]}],
        },
    )
    assert approved["approved"] and not approved["skipped"], approved


def bind_and_notify(system, buyer):
    """采购主管：维护供应商群 → 准备合同（外贸）→ 填写并登记通知。"""
    line, engine = buyer.line, system.engine
    (task,) = rows(engine, "SELECT * FROM task_tasks WHERE status <> 'superseded'")
    board = buyer.post("/api/task/board/query", {"businessLine": line})
    assert board["total"] == 1
    path = f"/api/tasks/{task['id']}"
    groups = "/api/task/supplier-groups"
    saved = buyer.post(
        f"{groups}/save",
        {"businessLine": line, "chatId": "wr001", "supplierId": str(task["supplier_id"]), "revision": 0},
    )
    assert saved
    profiles = buyer.post(f"{groups}/profiles/query", {"businessLine": line, "status": "bound"})
    assert profiles["total"] == 1
    if line == "trade":
        for document in buyer.get(path)["documents"]:
            buyer.post(f"{path}/documents/{document['orderId']}/prepare")
    detail = buyer.get(path)
    assert detail["task"]["status"] == "notify_pending", detail["task"]
    draft = {"revision": 0, "groupName": "上海供应商开票群", "employee": "张三", "message": "请开票"}
    buyer.post(f"{path}/notification/draft", draft)
    sent = {"revision": 1, "sentAt": datetime.now(UTC).isoformat(), "note": "已发送", "confirmed": True}
    noted = buyer.post(f"{path}/notification/record", sent)
    assert noted["task"]["status"] == "awaiting_invoice"
    return task, path


def receive_invoice(system, finance, ticket, buyer_name):
    """财务主管：导入发票 → 审核整单建议。"""
    body = {"filename": "发票.xlsx", "content": workbook([ticket])}
    preview = finance.post("/api/invoices/import/preview", body)
    finance.post("/api/invoices/import/confirm", {**body, "previewToken": preview["previewToken"]})
    (head,) = rows(system.engine, "SELECT id FROM invoice_headers")
    # 合成表格不含购买方；回写要求发票抬头与采购公司一致。
    with system.engine.begin() as connection:
        connection.execute(
            text("UPDATE invoice_headers SET buyer_name=:name, buyer_name_normalized=:key"),
            {"name": buyer_name, "key": normalize_name(buyer_name)},
        )
    queue = finance.post("/api/matching/invoice-queue/query")
    assert queue["total"] == 1
    view = finance.get(f"/api/matching/invoices/{head['id']}")
    (group,) = view["groups"]
    finance.post(
        f"/api/matching/groups/{group['id']}/confirm", {"invoiceId": str(head["id"]), "note": "已核对"}
    )
    status = finance.get(f"/api/writeback/invoices/{head['id']}")
    assert status["ready"], status
    return head["id"]


def upload_signed(system, buyer, filename):
    pdf = base64.b64encode(b"%PDF-1.4 signed").decode()
    saved = buyer.post(
        "/api/tasks/signed-contracts/upload", {"files": [{"filename": filename, "content": pdf}]}
    )
    assert [item["status"] for item in saved["items"]] == ["saved"], saved


def upload_task_invoice(system, buyer, task_id, ticket_no):
    """采购可从列表批量上传或任务详情上传本端发票；另一业务端即使知道发票号码也不能归档。"""
    path = "/api/matching/invoice-files/upload"
    pdf = base64.b64encode(b"%PDF-1.4 invoice").decode()
    body = {"files": [{"filename": f"{ticket_no}.pdf", "content": pdf}]}
    scoped = {**body, "taskScope": {"taskId": str(task_id)}}
    stranger = system.people["purchase_manager", OTHER[buyer.line]]
    stranger.post(path, scoped, status=403)
    assert [item["status"] for item in stranger.post(path, body)["items"]] == ["not_ready"]
    assert not rows(system.engine, "SELECT id FROM matching_invoice_files")
    # 外贸先走列表、电商先走详情，两个入口都实际归档一次；再次上传同一文件不重复登记。
    first, again = (body, scoped) if buyer.line == "trade" else (scoped, body)
    for request in (first, again):
        saved = buyer.post(path, request)
        assert [item["status"] for item in saved["items"]] == ["saved"], saved
    assert len(rows(system.engine, "SELECT id FROM matching_invoice_files")) == 1
    assert buyer.get(f"/api/tasks/{task_id}")["invoiceFiles"]["pendingCount"] == 0


def assert_boundaries(system, finance, buyer, task_id):
    """有真实单据后再验越权：拒绝必须来自权限，而不是数据不存在。"""
    for method, path in FINANCE_ONLY:
        buyer.call(method, path, {}, status=403)
    for person in (finance, buyer):
        for method, path in ADMIN_ONLY:
            person.call(method, path, {}, status=403)
        # 单端人员不能通过请求头切到另一端。
        person.post("/api/task/board/query", {"businessLine": OTHER[person.line]}, status=403)
        person.post(
            "/api/task/board/query",
            {"businessLine": OTHER[person.line]},
            status=403,
            line=OTHER[person.line],
        )
    for role in ("finance_manager", "purchase_manager"):
        stranger = system.people[role, OTHER[finance.line]]
        stranger.get(f"/api/tasks/{task_id}", status=403)
        assert stranger.post("/api/task/board/query", {"businessLine": stranger.line})["total"] == 0
        assert stranger.get(f"/api/writeback/tasks?businessLine={stranger.line}")["items"] == []


def check_overviews(finance, buyer):
    """两个主管都能打开并导出工作台、应收看板。"""
    for person in (finance, buyer):
        workbench = person.post("/api/matching/workbench/query")
        assert workbench["businessLine"] == person.line
        person.post("/api/matching/workbench/export")
        assert person.post("/api/task/recovery/query", {"businessLine": person.line})
        person.post("/api/task/recovery/export", {"businessLine": person.line})


def test_default_role_pages_and_session(system):
    assert default_pages("purchase_manager") == PURCHASE_PAGES
    assert default_pages("finance_manager") == [page for page in PAGE_CODES if page != "access"]
    for (role, line), person in system.people.items():
        user, finance = person.user, role == "finance_manager"
        assert user["accessLines"] == [line]
        assert user["pages"] == (FINANCE_PAGES[line] if finance else PURCHASE_PAGES)
        assert user["canImportCustoms"] is user["canUseInvoicePool"] is finance
        assert user["canUploadTaskInvoices"] is True
        assert user["canManageAccess"] is False


@pytest.mark.parametrize("role", ["finance", "finance_manager"])
def test_finance_review_page_follows_authorized_line(role):
    """财务专员与主管按业务访问范围显示对应的财务核对；双端授权随当前端切换。"""
    review = {"trade": "finance", "ecommerce": "ecommerce-finance"}
    for lines in (["trade"], ["ecommerce"], ["trade", "ecommerce"]):
        scope = workspace([role], lines, default_pages(role))
        assert list(scope["pagesByLine"]) == lines
        for line, pages in scope["pagesByLine"].items():
            assert [page for page in pages if page in review.values()] == [review[line]]
            user = {"kind": "local", "roles": [{"code": role}], **scope}
            route = {
                "trade": "/api/review/declarations/{declaration_id}/approve",
                "ecommerce": "/api/review/ecommerce/declarations/{declaration_id}/approve",
            }
            assert request_line(user, "POST", route[line], line) == line
            with pytest.raises(ApiError):
                request_line(user, "POST", route[OTHER[line]], line)
    assert not workspace([role], [], default_pages(role))["pages"]


def test_trade_journey(system):
    finance, buyer = team(system, "trade")
    save(system.ns, system.engine, bundle([purchase()], [customs("870")]))
    with system.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE source_parent_orders SET currency_internal_id='1',"
                " supplier_id=(SELECT id FROM source_suppliers LIMIT 1)"
            )
        )
    system.app.state.review_calculations.rebuild()
    lines = rows(system.engine, "SELECT * FROM source_customs_lines ORDER BY id")
    number = rows(system.engine, "SELECT declaration_no FROM source_customs_declarations")[0][
        "declaration_no"
    ]
    import_receipt(
        system,
        finance,
        [
            row(number, f"{index:02}", line["declaration_name"], line["unit"], line["quantity"])
            for index, line in enumerate(lines, 1)
        ],
    )
    approve_customs(finance)
    assert not rows(system.engine, "SELECT id FROM task_tasks")
    (item,) = finance.post("/api/review/declarations/query")["groups"]
    finance.post(f"/api/review/declarations/{item['id']}/approve", {"contentSha256": item["contentSha256"]})

    task, path = bind_and_notify(system, buyer)
    ink, fluid = ("墨水", "个", "10", "88.94", "11.56"), ("清洗液", "个", "10", "17.70", "2.30")
    ticket_no = "26000000000000008999"
    invoice_id = receive_invoice(
        system, finance, invoice(ticket_no, [ink, fluid], remark="SUB-200"), "采购公司A"
    )
    assert buyer.get(path)["task"]["status"] == "documents_incomplete"
    upload_task_invoice(system, buyer, task["id"], ticket_no)
    upload_signed(system, buyer, "SUB-200.pdf")
    assert buyer.get(path)["signedContracts"][0]["uploaded"] is True

    (listed,) = buyer.get("/api/writeback/tasks?businessLine=trade")["items"]
    system.fake.answer = answer = result()
    answer["account"] = system.ns.settings.account
    answer["query"]["invoiceNumber"] = ticket_no
    answer["registrationCheck"] = {"invoiceNumber": ticket_no, "records": []}
    root = f"/api/writeback/tasks/{listed['id']}"
    current = buyer.get(root)
    current = buyer.post(f"{root}/refresh", {"revision": current["revision"]})
    assert current["actions"]["confirm"], current["reason"]
    current = buyer.post(
        f"{root}/confirm",
        {
            "revision": current["revision"],
            "requestId": str(uuid4()),
            "confirmScope": True,
            "allocations": [
                {"allocationId": a["allocationId"], "billId": "395762", "amount": a["amount"]}
                for a in current["allocations"]
            ],
        },
    )
    assert not system.fake.writes
    done = buyer.post(f"{root}/execute", {"revision": current["revision"]})
    assert done["state"] == "applied" and len(system.fake.writes) == 1
    # 财务主管能在比对页看到同一结果。
    assert finance.get(f"/api/writeback/invoices/{invoice_id}")["task"]["state"] == "applied"
    check_overviews(finance, buyer)
    assert_boundaries(system, finance, buyer, task["id"])


def test_ecommerce_journey(system, monkeypatch):
    finance, buyer = team(system, "ecommerce")
    number, parent = "223120260005227144", "PO20261211"
    source = logistics_row(1, "哑铃", "套", "300", "2832.90")
    source["sources"] = [
        {
            "packingLineId": "pack-1",
            "purchaseOrderNo": parent,
            "customOrderNo": parent,
            "supplier": "电商供应商1",
            "unit": "套",
            "quantity": "300",
            "allocatedQuantity": "300",
            "taxIncludedUnitPrice": "10",
            "taxIncludedAmount": "3000",
        }
    ]
    with system.engine.begin() as connection:
        insert_source(connection, 1, scope=system.app.state.logistics_jobs.scope, rows=[source])
    import_receipt(system, finance, [row(number, "01", "哑铃", "套", 300, total="2832.90")])
    approve_customs(finance)
    assert not rows(system.engine, "SELECT id FROM task_tasks")
    (item,) = finance.post("/api/review/ecommerce/query")["items"]
    review = f"/api/review/ecommerce/declarations/{item['id']}"
    detail = finance.get(review)
    assert detail["finance"]["allowed"], detail["finance"]
    finance.post(f"{review}/approve", {"token": detail["finance"]["token"], "note": "已核对"})

    task, path = bind_and_notify(system, buyer)
    order = buyer.get(path)["contractRows"][0]["orderNumber"]
    ticket_no = "26000000000000008362"
    receive_invoice(
        system,
        finance,
        invoice(ticket_no, [("哑铃", "套", "300", "3000", "0")], seller="电商供应商1", remark=order),
        "上海毅烁供应链管理有限公司",
    )
    (line,) = rows(system.engine, "SELECT status, received_amount FROM task_lines")
    assert line["status"] == "received" and line["received_amount"] == 3000
    upload_task_invoice(system, buyer, task["id"], ticket_no)
    upload_signed(system, buyer, f"{order}.pdf")
    assert buyer.get(path)["signedContracts"][0]["uploaded"] is True

    system.fake.answer = answer = result()
    answer["account"] = system.ns.settings.account
    answer["vendor"]["name"] = "电商供应商1"
    answer["query"]["invoiceNumber"] = ticket_no
    answer["registrationCheck"] = {"invoiceNumber": ticket_no, "records": []}
    (target,) = answer["purchaseOrders"]
    target.update(number=parent, subsidiaryName="上海毅烁供应链管理有限公司")
    # 同一采购单有两张账单，任何一张都不够整票，须由采购人员分配。
    target["bills"][0]["amounts"].update(payable="2000.00", available="2000.00", remaining="2000.00")
    second = deepcopy(target["bills"][0])
    second.update(billId="395763", billNumber="TEST-BILL-2")
    target["bills"].append(second)
    monkeypatch.setattr(
        "backend.integrations.netsuite.relation_sources.read_suiteql_rows",
        lambda ns, query: [{"id": "100", "tranid": parent, "supplierid": "77"}],
    )
    (listed,) = buyer.get("/api/writeback/tasks?businessLine=ecommerce")["items"]
    root = f"/api/writeback/tasks/{listed['id']}"
    current = buyer.get(root)
    current = buyer.post(f"{root}/refresh", {"revision": current["revision"]})
    # 电商账单分配由采购人员负责；财务主管可查看，不能代为分配。
    assert current["actions"]["confirm"], current["reason"]
    assert not finance.get(root)["actions"]["confirm"]
    plan = {
        "revision": current["revision"],
        "requestId": str(uuid4()),
        "confirmScope": True,
        "billSplits": [
            {"orderKey": current["orders"][0]["subPurchaseOrderId"], "billId": bill, "amount": amount}
            for bill, amount in (("395762", "2000.00"), ("395763", "1000.00"))
        ],
    }
    finance.post(f"{root}/confirm", plan, status=403)
    current = buyer.post(f"{root}/confirm", plan)
    if current["state"] == "needs_preview":
        current = buyer.post(
            f"{root}/preview/confirm", {"revision": current["revision"], "confirmScope": True}
        )
    done = buyer.post(f"{root}/execute", {"revision": current["revision"]})
    assert done["state"] == "applied" and len(system.fake.writes) == 1
    check_overviews(finance, buyer)
    assert_boundaries(system, finance, buyer, task["id"])
