"""隔离库电商双审到 NS 回写预览，NS 只读接口使用测试响应。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import Decimal
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest
from backend.core.errors import ApiError
from backend.modules.source.entity import logistics_declarations
from backend.modules.source.service.vendor_bill_query_service import VendorBillQueryService
from backend.modules.writeback.dto.task_dto import AllocationDraft, ConfirmPlan, ConfirmPreview
from backend.modules.writeback.policy.write_gate import WriteGate
from backend.modules.writeback.service.execute_service import ExecuteService
from backend.modules.writeback.service.query_service import QueryService
from backend.modules.writeback.service.task_service import TaskService
from backend.tests.invoice_files import invoice
from backend.tests.review.test_ecommerce_basis import engine as engine
from backend.tests.review.test_ecommerce_task_recovery import approve_finance, make_historical, setup_case
from backend.tests.test_matching import confirm_group, import_invoices, invoice_id
from backend.tests.test_matching import world as world
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import rows
from backend.tests.test_task import USER
from backend.tests.test_writeback_execute import OPEN, Gateway, response
from backend.tests.test_writeback_prepare import result
from sqlalchemy import select, update

NUMBERS = ["POE20260828065", "POD20260928028"]


@pytest.fixture
def ecommerce(engine, world, monkeypatch, request):
    _, approvals, body = setup_case(engine)
    with engine.begin() as connection:
        snapshot = connection.scalar(select(logistics_declarations.c.snapshot))
        for index, item in enumerate(snapshot["rows"][0]["sources"]):
            item.update(
                supplier="电商供应商1", purchaseOrderNo=str(1731938969 + index), customOrderNo=NUMBERS[index]
            )
        connection.execute(update(logistics_declarations).values(snapshot=snapshot))
    assert approvals.approve_batch(body, USER).approved
    approve_finance(approvals, 1, USER)
    # 参数 historical：发票在单审任务上完成匹配，之后才由财务补审。
    # 参数为金额时：票面合计与两张原 PO 应开 3000 元存在差额。
    param = getattr(request, "param", None)
    historical = param == "historical"
    amount = "3000" if historical or not param else param
    if historical:
        make_historical(engine)
    number = "26000000000000008362"
    import_invoices(
        world,
        [
            invoice(
                number, [("哑铃", "套", "300", amount, "0")], seller="电商供应商1", remark=" ".join(NUMBERS)
            )
        ],
    )
    target = invoice_id(engine, number)
    confirm_group(world, target, "一份电商合同下两张马帮原单")
    tasks = TaskService(engine, "prod")
    if historical:
        status = tasks.recheck(target, USER, line="ecommerce")
        assert not status["ready"] and "海关和财务审核" in status["reason"] and not status["task"]
        approve_finance(approvals, 1, USER)
        assert tasks.recheck(target, USER, line="ecommerce")["ready"]
    status = tasks.invoice(target, line="ecommerce")
    assert status["ready"], status
    task_id = int(status["task"]["id"])
    data = result()
    data["vendor"]["name"] = "电商供应商1"
    data["query"].update(invoiceNumber=number, purchaseOrderIds=["100", "101"])
    data["registrationCheck"] = {"invoiceNumber": number, "records": []}
    orders = data["purchaseOrders"]
    orders.append(deepcopy(orders[0]))
    headers = []
    for i, order in enumerate(orders):
        order.update(number=NUMBERS[i], id=str(100 + i), subsidiaryName="上海毅烁供应链管理有限公司")
        headers.append({"id": order["id"], "tranid": order["number"], "supplierid": "77"})
        bill = order["bills"][0]
        bill.update(billId=str(300 + i), purchaseOrderId=order["id"])
        bill["amounts"].update(payable="2000.00", available="2000.00", remaining="2000.00")

    def lookup(ns, query):
        assert "PurchOrd" in query and all(value in query for value in NUMBERS)
        assert "EC-" not in query and "1731938969" not in query
        return headers

    def read(criteria):
        assert criteria == data["query"]
        return data

    monkeypatch.setattr("backend.integrations.netsuite.relation_sources.read_suiteql_rows", lookup)
    ns = SimpleNamespace(
        settings=SimpleNamespace(account="prod"), validate=lambda record: None, vendor_bill_query=read
    )
    service = QueryService(tasks, VendorBillQueryService(ns))

    def refresh():
        return service.refresh(task_id, tasks.get(task_id)["revision"], USER, roles={"purchaser"})

    return SimpleNamespace(
        refresh=refresh, tasks=tasks, data=data, headers=headers, task_id=task_id, invoice_id=target
    )


def test_merged_contract_uses_each_mabang_po(ecommerce):
    case = ecommerce
    with pytest.raises(ApiError, match="当前业务端"):
        case.tasks.check_task_line(case.task_id, "trade")
    with pytest.raises(ApiError, match="当前业务端"):
        case.tasks.invoice(case.invoice_id, line="trade")
    task = case.refresh()
    assert task["state"] == "ready", task["reason"]
    assert not task["writeback"]["allowed"]
    assert all(
        not bill["issues"] for order in task["candidates"]["purchaseOrders"] for bill in order["bills"]
    )
    assert len({order["orderNo"] for order in task["orders"]}) == 1
    assert {order["mabangId"] for order in task["orders"]} == {"1731938969", "1731938970"}
    assert {(o["parentOrderNo"], o["parentOrderId"]) for o in task["orders"]} == set(
        zip(NUMBERS, ["100", "101"], strict=True)
    )
    assert {(o["purchaseOrderId"], o["billId"], o["amount"]) for o in task["request"]["preview"]} == {
        ("100", "300", "1500.00"),
        ("101", "301", "1500.00"),
    }
    assert all(not a["subPurchaseOrderId"] for a in task["plan"]["allocations"])
    assert case.tasks.recheck(case.invoice_id, USER, line="ecommerce")["task"]["id"] == str(case.task_id)
    gateway = Gateway(response)
    case.tasks.gate = WriteGate(OPEN)
    executor = ExecuteService(case.tasks, gateway)
    case.tasks.account = "another"
    with pytest.raises(ApiError, match="账套"):
        executor.execute(case.task_id, task["revision"], USER)
    assert not gateway.calls
    case.tasks.account = "prod"
    done = executor.execute(case.task_id, task["revision"], USER)
    assert done["state"] == "applied", done["reason"]
    [payload] = gateway.calls
    assert payload["vendorId"] == "77"
    assert {(b["purchaseOrderId"], b["billId"], b["amount"]) for b in payload["bills"]} == {
        ("100", "300", "1500.00"),
        ("101", "301", "1500.00"),
    }
    assert "EC-" not in str(payload)
    with pytest.raises(ApiError):
        executor.execute(case.task_id, done["revision"], USER)
    assert len(gateway.calls) == 1


@pytest.mark.parametrize("ecommerce", ["3000.69"], indirect=True)
def test_small_invoice_excess_is_written_after_preview_confirmation(engine, ecommerce):
    """票面多 0.69 元：计入一张账单并要求确认预览，匹配与收票台账保持原值。"""
    case = ecommerce
    task = case.refresh()
    assert task["state"] == "needs_preview" and "0.69" in task["reason"]
    assert task["tail"] == {"amount": "0.69", "note": "一份电商合同下两张马帮原单"}
    assert sorted(row["amount"] for row in task["request"]["preview"]) == ["1500.00", "1500.69"]
    amounts = "SELECT amount FROM matching_allocations WHERE status='confirmed'"
    assert [Decimal(row["amount"]) for row in rows(engine, amounts)] == [1500, 1500]
    received = rows(engine, "SELECT received_amount, over_invoiced FROM task_lines")
    assert all(Decimal(row["received_amount"]) == 1500 and not row["over_invoiced"] for row in received)
    gateway = Gateway(response)
    case.tasks.gate = WriteGate(OPEN)
    executor = ExecuteService(case.tasks, gateway)
    with pytest.raises(ApiError):
        executor.execute(case.task_id, task["revision"], USER)
    body = ConfirmPreview(revision=task["revision"], confirmScope=True)
    ready = executor.confirm_preview(case.task_id, body, USER)
    done = executor.execute(case.task_id, ready["revision"], USER)
    assert done["state"] == "applied", done["reason"]
    [payload] = gateway.calls
    assert payload["invoice"]["amount"] == "3000.69"
    assert sum(Decimal(bill["amount"]) for bill in payload["bills"]) == Decimal("3000.69")
    # 写入后调低上限不代表审核内容变化，不提示人工核对 NS。
    case.tasks.tail_limit = Decimal(0)
    case.tasks.recheck(case.invoice_id, USER, line="ecommerce")
    current = case.tasks.get(case.task_id)
    assert (current["state"], current["reason"]) == (done["state"], done["reason"])


@pytest.mark.parametrize("ecommerce", ["3000.69"], indirect=True)
def test_lowering_and_restoring_the_limit(ecommerce):
    """未写入的任务随上限调低失效；恢复上限后重新排队，不留在失效状态。"""
    case = ecommerce
    revision = case.refresh()["revision"]
    case.tasks.tail_limit = Decimal("0.68")
    assert case.tasks.get(case.task_id)["state"] == "stale"
    gateway = Gateway(response)
    case.tasks.gate = WriteGate(OPEN)
    with pytest.raises(ApiError):
        ExecuteService(case.tasks, gateway).execute(case.task_id, revision, USER)
    assert not gateway.calls
    status = case.tasks.recheck(case.invoice_id, USER, line="ecommerce")
    assert not status["ready"] and "0.68" in status["reason"]
    case.tasks.tail_limit = Decimal("0.69")
    status = case.tasks.recheck(case.invoice_id, USER, line="ecommerce")
    assert status["ready"] and status["task"]["state"] == "queued"
    assert status["task"]["id"] == str(case.task_id)
    assert case.refresh()["state"] == "needs_preview"


@pytest.mark.parametrize("ecommerce", ["3000.52"], indirect=True)
def test_invoice_excess_does_not_bypass_bill_capacity(ecommerce):
    case = ecommerce
    for order in case.data["purchaseOrders"]:
        order["bills"][0]["amounts"].update(payable="1500.00", available="1500.00", remaining="1500.00")
    task = case.refresh()
    assert task["state"] == "blocked" and "额度" in task["reason"]
    assert not task["request"]


@pytest.mark.parametrize("ecommerce", ["historical"], indirect=True)
def test_supplemented_history_enters_writeback_with_preview_confirmation(ecommerce):
    """历史单审补审后沿用原匹配生成回写任务；写入 NS 前必须人工确认预览。"""
    case = ecommerce
    task = case.refresh()
    assert task["state"] == "needs_preview", task["reason"]
    gateway = Gateway(response)
    case.tasks.gate = WriteGate(OPEN)
    executor = ExecuteService(case.tasks, gateway)
    with pytest.raises(ApiError):
        executor.execute(case.task_id, task["revision"], USER)
    assert not gateway.calls
    ready = executor.confirm_preview(
        case.task_id, ConfirmPreview(revision=task["revision"], confirmScope=True), USER
    )
    assert ready["state"] == "ready"


def test_ecommerce_rejects_ambiguous_targets(ecommerce):
    case = ecommerce
    missing = case.headers.pop()
    assert "未找到" in case.refresh()["reason"]
    case.headers.append({**missing, "tranid": NUMBERS[0]})
    assert "唯一" in case.refresh()["reason"]
    case.headers[-1] = missing
    order = case.data["purchaseOrders"][0]
    order["bills"].append({**order["bills"][0], "billId": "999"})
    task = case.refresh()
    assert task["state"] == "needs_confirmation" and task["actions"]["confirm"]
    assert not task["request"] and not task["plan"]
    order["bills"].clear()
    order["status"] = "NO_BILLS"
    assert case.refresh()["state"] == "waiting_bill"
    case.data["vendor"]["name"] = "不相关的供应商"
    assert "供应商" in case.refresh()["reason"]
    case.data["vendor"]["name"] = "电商供应商1"
    order["subsidiaryName"] = "其他公司"
    assert "抬头" in case.refresh()["reason"]
    case.tasks.account = "another"
    assert "账套" in case.refresh()["reason"]


def multi_bill(case):
    first = case.data["purchaseOrders"][0]["bills"]
    first.append({**deepcopy(first[0]), "billId": "999", "billNumber": "TEST-999"})
    task = case.refresh()
    assert task["state"] == "needs_confirmation", task["reason"]
    orders = {r["parentOrderId"]: r for r in task["orders"]}
    assert orders["100"]["eligibleBillIds"] == ["300", "999"]
    assert orders["101"]["eligibleBillIds"] == ["301"]

    def selection(*parts):
        return ConfirmPlan(
            revision=task["revision"],
            requestId=uuid4(),
            confirmScope=True,
            evidence="已核对结算单",
            billSplits=[
                {"orderKey": orders[parent]["subPurchaseOrderId"], "billId": bill, "amount": amount}
                for parent, bill, amount in parts
            ],
        )

    return task, selection


def test_purchase_assigns_two_bills_and_confirms_preview(ecommerce):
    case = ecommerce
    task, selection = multi_bill(case)
    body = selection(("100", "300", "850"), ("100", "999", "650.00"), ("101", "301", "1500.0"))

    def confirm(roles):
        return case.tasks.confirm(case.task_id, body, USER, roles=roles)

    assert not case.tasks.get(case.task_id, roles={"viewer"})["actions"]["confirm"]
    with pytest.raises(ApiError, match="采购人员"):
        confirm({"viewer"})
    planned = confirm({"purchaser"})
    assert planned["state"] == "needs_preview" and not planned["actions"]["execute"]
    assert len(planned["plan"]["orders"]) == 3
    assert confirm({"purchaser"})["revision"] == planned["revision"]
    assert {(v["billId"], v["amount"]) for v in planned["request"]["preview"]} == {
        ("300", "850.00"),
        ("999", "650.00"),
        ("301", "1500.00"),
    }
    case.tasks.gate = WriteGate(OPEN)
    gateway = Gateway(response)
    executor = ExecuteService(case.tasks, gateway)
    with pytest.raises(ApiError):
        executor.execute(case.task_id, planned["revision"], USER)
    assert not gateway.calls
    account = case.tasks.account
    case.tasks.account = "different-account"
    assert not case.tasks.get(case.task_id)["actions"]["confirmPreview"]
    with pytest.raises(ApiError, match="账套"):
        executor.confirm_preview(
            case.task_id, ConfirmPreview(revision=planned["revision"], confirmScope=True), USER
        )
    case.tasks.account = account
    ready = executor.confirm_preview(
        case.task_id, ConfirmPreview(revision=planned["revision"], confirmScope=True), USER
    )
    done = executor.execute(case.task_id, ready["revision"], USER)
    assert done["state"] == "applied"
    [payload] = gateway.calls
    assert {(v["billId"], v["purchaseOrderId"], v["amount"]) for v in payload["bills"]} == {
        ("300", "100", "850.00"),
        ("999", "100", "650.00"),
        ("301", "101", "1500.00"),
    }


def test_purchase_bill_selection_guards(ecommerce):
    case = ecommerce
    task, selection = multi_bill(case)
    other = ("101", "301", "1500")

    def confirm(*parts):
        return case.tasks.confirm(case.task_id, selection(*parts), USER, roles={"purchase_manager"})

    for targets, reason in [
        ([("100", "301", "1500"), other], "当前原 PO"),
        ([("100", "300", "700"), ("100", "300", "800"), other], "重复"),
        ([("100", "300", "0"), other], "正数"),
        ([("100", "300", "1499.99"), other], "应分"),
        ([("100", "300", "1900"), ("101", "301", "1100")], "应分"),
        ([("100", "300", "1500"), ("101", "301", "1499")], "应分"),
        ([("100", "300", "2001"), other], "超过"),
    ]:
        with pytest.raises(ApiError, match=reason):
            confirm(*targets)
    assert not case.tasks.get(case.task_id)["plan"]
    selected = confirm(("100", "999", "1500"), other)
    assert {v["billId"] for v in selected["request"]["preview"]} == {"999", "301"}
    case.refresh()
    with pytest.raises(ApiError, match="版本"):
        confirm(("100", "999", "1500"), other)


def test_purchase_blocked_when_no_usable_balance(ecommerce):
    case = ecommerce
    bills = case.data["purchaseOrders"][0]["bills"]
    bills.append({**deepcopy(bills[0]), "billId": "999", "voided": True})
    bills[0]["amounts"].update(payable="1000.00", remaining="1000.00", available="1000.00")
    task = case.refresh()
    assert task["state"] == "blocked" and "额度" in task["reason"]
    assert not task["actions"]["confirm"]
    order = next(v for v in task["orders"] if v["parentOrderId"] == "100")
    assert order["eligibleBillIds"] == ["300"]


def test_mysql_competing_ecommerce_bill_selections(engine, ecommerce):
    if engine.dialect.name != "mysql":
        pytest.skip("仅用 MySQL 验证电商分配并发")
    case = ecommerce
    _, selection = multi_bill(case)
    barrier = Barrier(2)

    def submit(bill_id):
        body = selection(("100", bill_id, "1500"), ("101", "301", "1500"))
        barrier.wait(timeout=10)
        try:
            return case.tasks.confirm(case.task_id, body, USER, roles={"purchaser"})["state"]
        except ApiError as error:
            assert error.status == 409 and "版本" in error.message
            return "stale_revision"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, ["300", "999"]))
    assert sorted(results) == ["needs_preview", "stale_revision"]
    task = case.tasks.get(case.task_id)
    selected = "300" if results[0] == "needs_preview" else "999"
    assert {item["billId"] for item in task["request"]["preview"]} == {selected, "301"}
    assert sum(event["action"] == "plan_confirmed" for event in task["audit"]) == 1


def test_mixed_po_progress_and_confirmation(ecommerce):
    case = ecommerce
    task, selection = multi_bill(case)
    manual, automatic = sorted(
        task["allocationProgress"]["groups"], key=lambda row: row["parentOrderNo"], reverse=True
    )
    assert manual["automaticBillId"] is None and manual["remaining"] == "1500.00"
    assert automatic["automaticBillId"] == "301" and automatic["assigned"] == "1500.00"
    assert automatic["status"] == "自动匹配" and automatic["remaining"] == "0.00"

    def progress(value, roles=("purchaser",), revision=task["revision"]):
        body = AllocationDraft(
            revision=revision,
            billSplits=[
                {"orderKey": manual["orderKey"], "billId": "300", "amount": "850"},
                {"orderKey": manual["orderKey"], "billId": "999", "amount": value},
            ],
        )
        return case.tasks.allocation_progress(case.task_id, body, USER, roles=roles)

    for value, remaining in [("649.99", "0.01"), ("650.01", "-0.01"), ("", "650.00"), ("650.001", "650.00")]:
        trial = progress(value)
        assert not trial["allowed"]
        row = next(r for r in trial["groups"] if r["orderKey"] == manual["orderKey"])
        assert row["remaining"] == remaining
    assert progress("650")["allowed"]
    with pytest.raises(ApiError, match="采购人员"):
        progress("650", roles=("viewer",))
    with pytest.raises(ApiError, match="版本"):
        progress("650", revision=task["revision"] + 1)
    unchanged = case.tasks.get(case.task_id)
    assert not unchanged["plan"] and not unchanged["request"] and unchanged["revision"] == task["revision"]
    selected = selection(("100", "300", "850"), ("100", "999", "650"))
    result = case.tasks.confirm(case.task_id, selected, USER, roles={"purchaser"})
    assert result["state"] == "needs_preview" and result["actions"]["confirmPreview"]
    assert {(r["billId"], r["amount"]) for r in result["request"]["preview"]} == {
        ("300", "850.00"),
        ("999", "650.00"),
        ("301", "1500.00"),
    }
    with pytest.raises(ApiError, match="版本"):
        progress("650")
