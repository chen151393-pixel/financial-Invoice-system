"""回写详情的进度、开票金额与核对结论；使用隔离库与伪造写入接口。"""

import pytest
from backend.integrations.netsuite.client import WriteOutcomeUnknown
from backend.modules.writeback.vo.progress_vo import bill_usage, steps
from backend.tests.test_writeback_execute import execute, response, setup
from backend.tests.test_writeback_prepare import engine as engine
from backend.tests.test_writeback_prepare import ns as ns
from backend.tests.test_writeback_prepare import prepared as prepared
from backend.tests.test_writeback_prepare import query, result
from backend.tests.test_writeback_prepare import world as world
from backend.tests.test_writeback_repair import partial_task, repaired, run


def step(task, key):
    return next(row for row in task["steps"] if row["key"] == key)


def test_amounts_and_steps_move_from_waiting_to_registered(prepared):
    waiting = query(prepared)
    assert waiting["billUsage"] == [] and waiting["checks"] is None
    assert step(waiting, "match")["state"] == "current"
    tasks, executor, _ = setup(prepared, payload=result())
    ready = tasks.get(prepared.task_id)
    [bill] = ready["billUsage"]
    # 账单 1000.00，本次 120.50：写入前按现值展示，写入后金额由后端给出。
    assert bill["total"] == "1000.00" and bill["amount"] == "120.50"
    assert bill["current"] == bill["before"] == {"billed": "0.00", "remaining": "1000.00"}
    assert bill["after"] == {"billed": "120.50", "remaining": "879.50"}
    assert (bill["beforePercent"], bill["amountPercent"]) == ("0.00", "12.05")
    assert bill["result"] == "pending" and bill["purchaseOrderNo"] == "PO-100"
    assert ready["checks"]["passed"] and ready["checks"]["summary"] == "5 项全部通过"
    assert step(ready, "write") == {
        "key": "write",
        "label": "写入 NS",
        "state": "current",
        "description": "待写入",
    }
    done = execute(tasks, executor, prepared)
    [bill] = done["billUsage"]
    assert bill["result"] == "updated" and bill["current"] == bill["after"]
    assert step(done, "write")["description"] == "已登记，记录 7001"
    assert all(row["state"] == "done" for row in done["steps"])
    # 库内时间为 UTC，接口须带时区标记，页面才能换算为北京时间。
    assert done["request"]["finishedAt"].endswith("Z") and done["plan"]["confirmedAt"].endswith("Z")
    assert all(row["at"].endswith("Z") for row in done["audit"])


def test_inconsistent_bill_is_flagged_for_checking(prepared):
    payload = result()
    bill = payload["purchaseOrders"][0]["bills"][0]
    bill["amounts"].update(received="30.00", available="970.00")
    bill.update(details={"count": 1, "total": "20.00"}, consistent=False)
    tasks, _, _ = setup(prepared, payload=payload)
    task = tasks.get(prepared.task_id)
    assert task["state"] == "needs_preview"
    assert task["checks"]["summary"] == "1 项须核对"
    # 此前已开票 3%，与本次开票分段展示。
    [usage] = task["billUsage"]
    assert usage["beforePercent"] == "3.00" and usage["after"]["remaining"] == "849.50"
    [failed] = [row for row in task["checks"]["items"] if not row["passed"]]
    assert failed["key"] == "consistent" and failed["reason"]


def test_unknown_result_never_guesses_current_amounts(prepared):
    def lost(payload):
        raise WriteOutcomeUnknown("timeout")

    tasks, executor, _ = setup(prepared, respond=lost)
    task = execute(tasks, executor, prepared)
    [bill] = task["billUsage"]
    assert task["state"] == bill["result"] == "unknown"
    assert bill["current"] == {"billed": "", "remaining": ""}
    assert bill["after"]["billed"] == "120.50"
    assert step(task, "write")["state"] == "attention"


@pytest.mark.parametrize(
    ("status", "expected", "billed"),
    [("NOT_ATTEMPTED", "not_updated", "0.00"), ("FAILED", "unknown", "")],
)
def test_partial_only_reports_untouched_bill_as_not_updated(prepared, status, expected, billed):
    def partial(payload):
        body = response(payload, "PARTIAL")
        body["bills"] = [
            {"billId": row["billId"], "status": status, "amount": row["amount"]} for row in body["bills"]
        ]
        return body

    tasks, executor, _ = setup(prepared, respond=partial)
    task = execute(tasks, executor, prepared)
    [bill] = task["billUsage"]
    assert task["state"] == "partial" and bill["result"] == expected
    assert bill["current"]["billed"] == billed


def test_repair_result_replaces_earlier_bill_result(prepared):
    tasks = partial_task(prepared)
    task, _ = run(tasks, prepared, repaired)
    assert task["billUsage"][0]["result"] == "updated"


def test_rejected_repair_keeps_previous_per_bill_result():
    preview = [
        {
            "billId": bill_id,
            "billNumber": "BILL-" + bill_id,
            "purchaseOrderId": "100",
            "before": "0.00",
            "amount": "10.00",
            "after": "10.00",
            "available": "50.00",
            "detailsTotal": "0.00",
            "difference": "0.00",
            "consistent": True,
        }
        for bill_id in ("1", "2")
    ]
    task = {"state": "partial", "snapshot": {"sources": {}}, "candidates": None}
    written = {"bills": [{"billId": "1", "verified": True}, {"billId": "2", "status": "NOT_ATTEMPTED"}]}
    request = {
        "state": "partial",
        "ns_record_id": "7001",
        "preview": preview,
        "result": {"previous": written, "repair": {"status": "REJECTED", "written": False}},
    }
    assert [row["result"] for row in bill_usage(task, request)] == ["updated", "not_updated"]
    # 再次补写期间，已更新的账单仍显示写入后的金额。
    running = {**request, "state": "executing"}
    rows = bill_usage({**task, "state": "executing"}, running)
    assert [row["current"]["billed"] for row in rows] == ["10.00", "0.00"]


@pytest.mark.parametrize(
    ("state", "candidates", "request_row", "key", "expected"),
    [
        ("stale", None, None, "approved", "attention"),
        ("queued", None, None, "query", "current"),
        ("blocked", None, None, "query", "attention"),
        ("blocked", {"purchaseOrders": []}, None, "match", "attention"),
        ("blocked", {"purchaseOrders": []}, {"ns_record_id": None}, "write", "attention"),
        ("conflict", {"purchaseOrders": []}, None, "match", "skipped"),
    ],
)
def test_steps_stop_at_the_node_that_needs_work(state, candidates, request_row, key, expected):
    rows = steps({"state": state, "candidates": candidates}, request_row, {"allowed": False})
    assert next(row for row in rows if row["key"] == key)["state"] == expected
