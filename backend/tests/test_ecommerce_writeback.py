"""隔离库电商双审到 NS 回写预览，NS 只读接口使用测试响应。"""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from backend.core.errors import ApiError
from backend.modules.source.entity import logistics_declarations
from backend.modules.source.service.vendor_bill_query_service import VendorBillQueryService
from backend.modules.writeback.policy.write_gate import WriteGate
from backend.modules.writeback.service.execute_service import ExecuteService
from backend.modules.writeback.service.query_service import QueryService
from backend.modules.writeback.service.task_service import TaskService
from backend.tests.invoice_files import invoice
from backend.tests.review.test_ecommerce_basis import engine as engine
from backend.tests.review.test_ecommerce_task_recovery import approve_finance, setup_case
from backend.tests.test_matching import confirm_group, import_invoices, invoice_id
from backend.tests.test_matching import world as world
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_task import USER
from backend.tests.test_writeback_execute import OPEN, Gateway, response
from backend.tests.test_writeback_prepare import result
from sqlalchemy import select, update

NUMBERS = ["POE20260828065", "POD20260928028"]


@pytest.fixture
def ecommerce(engine, world, monkeypatch):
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
    number = "26000000000000008362"
    import_invoices(
        world,
        [
            invoice(
                number, [("哑铃", "套", "300", "3000", "0")], seller="电商供应商1", remark=" ".join(NUMBERS)
            )
        ],
    )
    target = invoice_id(engine, number)
    confirm_group(world, target, "一份电商合同下两张马帮原单")
    tasks = TaskService(engine, "prod")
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
        return service.refresh(task_id, tasks.get(task_id)["revision"], USER)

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
    assert task["state"] == "blocked" and "不唯一" in task["reason"]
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
