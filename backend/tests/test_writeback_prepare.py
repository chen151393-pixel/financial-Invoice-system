"""准备链路使用隔离库与合成来源；不触发真实 NS 写入。"""

from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest
from backend.core.errors import ApiError
from backend.core.write_lock import transaction
from backend.modules.matching.dto.matching_dto import CancelBody
from backend.modules.source.service.vendor_bill_query_service import VendorBillQueryService
from backend.modules.writeback.dao import task_dao
from backend.modules.writeback.dto.task_dto import ConfirmPlan, TaskQuery
from backend.modules.writeback.entity import plans, tasks
from backend.modules.writeback.service.query_service import QueryService
from backend.modules.writeback.service.queue_service import enqueue
from backend.modules.writeback.service.task_service import TaskService
from backend.tests.invoice_files import invoice
from backend.tests.matching_helpers import confirm_groups
from backend.tests.test_matching import FLUID, INK, USER, approve, import_invoices, invoice_id, proposals
from backend.tests.test_matching import engine as engine
from backend.tests.test_matching import ns as ns
from backend.tests.test_matching import world as world
from backend.tests.test_source_storage import bundle, customs, purchase, rows, save
from sqlalchemy import select, text


@pytest.fixture
def prepared(engine, ns, world):
    save(ns, engine, bundle([purchase()], [customs()]))
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE source_parent_orders SET currency_internal_id='1', supplier_id=(SELECT id FROM source_suppliers LIMIT 1)"
            )
        )
    approve(world, "CD870")
    import_invoices(world, [invoice("26000000000000008999", [INK, FLUID], remark="SUB-200")])
    target = invoice_id(engine, "26000000000000008999")
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE invoice_headers SET buyer_name='采购公司A', buyer_name_normalized='采购公司a' WHERE id=:id"
            ),
            {"id": target},
        )
    found = proposals(world, target)
    confirm_groups(world, target, USER)
    service = TaskService(engine, "prod")
    ready = service.invoice(target)
    assert ready["ready"], ready
    task_id = int(ready["task"]["id"])
    return SimpleNamespace(
        service=service,
        task_id=task_id,
        invoice_id=target,
        world=world,
        allocation_ids=[int(p.id) for p in found],
    )


def result():
    bill = {
        "billId": "395762",
        "billNumber": "TEST-BILL",
        "vendorId": "77",
        "purchaseOrderId": "100",
        "subPurchaseOrderId": "",
        "subsidiaryId": "1",
        "currencyId": "1",
        "currencyName": "人民币",
        "approvalStatus": "2",
        "voided": False,
        "hasTax": True,
        "amounts": {
            "remaining": "1000.00",
            "applied": "0.00",
            "payable": "1000.00",
            "received": "0.00",
            "available": "1000.00",
        },
        "details": {"count": 0, "total": "0.00"},
        "consistent": True,
    }
    return {
        "contractVersion": 3,
        "complete": True,
        "source": "vendor-bill-query",
        "account": "prod",
        "query": {"vendorId": "77", "purchaseOrderIds": ["100"]},
        "readStartedAt": "2026-10-28T00:00:00Z",
        "readCompletedAt": "2026-10-28T00:00:01Z",
        "status": "OK",
        "vendor": {"id": "77", "code": "TEST", "name": "合成供应商"},
        "purchaseOrders": [
            {
                "id": "100",
                "number": "PO-100",
                "vendorId": "77",
                "subsidiaryId": "1",
                "currencyId": "1",
                "currencyName": "人民币",
                "status": "FOUND",
                "bills": [bill],
            }
        ],
    }


def query(prepared, payload=None, during=None):
    data = deepcopy(result() if payload is None else payload)
    invoice_number = prepared.service.get(prepared.task_id)["invoiceNo"]
    if "query" in data:
        data["query"]["invoiceNumber"] = invoice_number
        data.setdefault("registrationCheck", {"invoiceNumber": invoice_number, "records": []})

    def call(criteria):
        assert criteria == {"vendorId": "77", "purchaseOrderIds": ["100"], "invoiceNumber": invoice_number}
        if during:
            during()
        return deepcopy(data)

    ns = SimpleNamespace(settings=SimpleNamespace(account="prod"), vendor_bill_query=call)
    service = QueryService(prepared.service, VendorBillQueryService(ns))
    current = prepared.service.get(prepared.task_id)
    return service.refresh(prepared.task_id, current["revision"], USER)


def confirmation(task):
    return ConfirmPlan(
        revision=task["revision"],
        requestId=uuid4(),
        confirmScope=True,
        evidence="已核实实际子公司 1 和母单结算归属，测试凭据 TEST-1",
        allocations=[
            {"allocationId": a["allocationId"], "billId": "395762", "amount": a["amount"]}
            for a in task["allocations"]
        ],
    )


def test_query_conflict_precedes_zero_capacity_and_manual_confirmation(engine, prepared):
    payload = result()
    number = prepared.service.get(prepared.task_id)["invoiceNo"]
    payload["registrationCheck"] = {
        "invoiceNumber": number,
        "records": [{"id": "7001", "number": number, "date": "2026-10-30"}],
    }
    bill = payload["purchaseOrders"][0]["bills"][0]
    bill["amounts"].update(received="1000.00", available="0.00")
    bill["details"] = {"count": 1, "total": "1000.00"}
    task = query(prepared, payload)
    assert task["state"] == "conflict" and "7001" in task["reason"]
    assert not task["actions"]["confirm"] and not task["actions"]["execute"]
    assert not task["writeback"]["allowed"] and task["plan"] is None
    assert task["candidates"]["registrationCheck"]["records"][0]["number"] == number
    with pytest.raises(ApiError, match="任务或候选版本已变化"):
        prepared.service.confirm(prepared.task_id, confirmation(task), USER)
    listing = prepared.service.list(TaskQuery())
    assert listing["counts"]["applied"] == 1
    assert listing["counts"]["attention"] == 0 and listing["counts"]["pending"] == 0
    assert prepared.service.list(TaskQuery(group="applied"))["items"][0]["id"] == task["id"]
    assert prepared.service.list(TaskQuery(group="attention"))["total"] == 0
    assert not rows(engine, "SELECT id FROM writeback_requests")


def test_old_query_script_cannot_pass_registration_check(prepared):
    def legacy(criteria):
        data = result()
        data["query"] = criteria
        return data  # 回显请求也不能替代真实登记核对结果

    gateway = VendorBillQueryService(
        SimpleNamespace(settings=SimpleNamespace(account="prod"), vendor_bill_query=legacy)
    )
    task = prepared.service.get(prepared.task_id)
    checked = QueryService(prepared.service, gateway).refresh(prepared.task_id, task["revision"], USER)
    assert checked["state"] == "blocked" and "升级只读查询脚本" in checked["reason"]
    assert not checked["actions"]["confirm"] and checked["candidates"] is None


def test_zero_capacity_alone_does_not_mean_this_invoice_is_registered(prepared):
    payload = result()
    bill = payload["purchaseOrders"][0]["bills"][0]
    bill["amounts"].update(received="1000.00", available="0.00")
    bill["details"] = {"count": 1, "total": "1000.00"}
    task = query(prepared, payload)
    assert task["state"] != "conflict"
    with pytest.raises(ApiError, match="超过可收发票额度"):
        prepared.service.confirm(prepared.task_id, confirmation(task), USER)


def test_atomic_enqueue_and_idempotent_confirmation(engine, prepared):
    assert prepared.service.list(TaskQuery())["total"] == 1
    prepared.service.recheck(prepared.invoice_id, USER)
    assert prepared.service.list(TaskQuery())["total"] == 1
    task = query(prepared)
    assert task["state"] == "needs_confirmation"  # 唯一账单不能证明精确归属。
    body = confirmation(task)
    done = prepared.service.confirm(prepared.task_id, body, USER)
    assert done["state"] == "ready" and done["writeback"]["allowed"] is False
    prepared.service.confirm(prepared.task_id, body, USER)
    with engine.connect() as connection:
        assert len(connection.execute(select(plans)).all()) == 1
    with pytest.raises(ApiError, match="请求编号"):
        prepared.service.confirm(
            prepared.task_id, body.model_copy(update={"evidence": "不同内容不能复用请求"}), USER
        )


def test_evidence_is_optional_and_audit_shows_feishu_name(engine, prepared):
    """2026-11-10：归属核实依据选填；处理记录、方案确认人显示飞书人员姓名，system 显示“系统”。"""
    from datetime import datetime, timezone

    from backend.modules.identity.dao import user_dao
    from backend.modules.identity.public import actor_names

    feishu = "user:fs:gebca2c7"
    with engine.begin() as connection:
        stamp = datetime.now(timezone.utc)
        user_dao.save(
            connection,
            {
                "user_id": "gebca2c7",
                "open_id": None,
                "union_id": None,
                "name": "张三",
                "avatar_url": None,
                "active": False,  # 已停用人员的历史记录仍显示姓名
                "inactive_reason": "已离职",
            },
            stamp,
        )
    task = query(prepared)
    body = confirmation(task).model_copy(update={"evidence": ""})
    done = prepared.service.confirm(prepared.task_id, body, feishu)
    assert done["state"] == "ready" and done["plan"]["evidence"] == ""
    assert done["plan"]["confirmedBy"] == feishu and done["plan"]["confirmedByName"] == "张三"
    names = {(row["action"], row["actorName"]) for row in done["audit"]}
    # 找不到人员的标识（此处为应急管理员）原样显示，不臆造姓名
    assert ("plan_confirmed", "张三") in names and ("queued", USER) in names
    with engine.connect() as connection:
        assert actor_names(connection, ["system", feishu, "", None]) == {"system": "系统", feishu: "张三"}


@pytest.mark.parametrize(
    "buyer, normalized, allowed",
    [(None, None, True), ("", "", True), ("采购公司A", "采购公司a", True), ("其他公司", "其他公司", False)],
)
def test_buyer_missing_or_matching_can_enqueue_but_mismatch_requires_review(
    engine, ns, world, buyer, normalized, allowed
):
    save(ns, engine, bundle([purchase()], [customs()]))
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE source_parent_orders SET currency_internal_id='1', supplier_id=(SELECT id FROM source_suppliers LIMIT 1)"
            )
        )
    approve(world, "CD870")
    import_invoices(world, [invoice("26000000000000008999", [INK, FLUID], remark="SUB-200")])
    target = invoice_id(engine, "26000000000000008999")
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE invoice_headers SET buyer_name=:buyer, buyer_name_normalized=:normalized WHERE id=:id"
            ),
            {"buyer": buyer, "normalized": normalized, "id": target},
        )
    confirm_groups(world, target, USER, "已核实发票分配")
    service = TaskService(engine, "prod")
    readiness = service.invoice(target)
    assert readiness["ready"] is allowed
    assert service.list(TaskQuery())["total"] == int(allowed)
    if allowed:
        assert readiness["task"]["state"] == "queued"
        service.recheck(target, USER)
        assert service.list(TaskQuery())["total"] == 1
        with engine.connect() as connection:
            snapshot = task_dao.current(connection, target)["snapshot"]
        assert snapshot["invoice"]["buyer_name"] == buyer
    else:
        assert readiness["task"] is None
        assert readiness["reason"] == "票面购买方与采购公司身份待核实"
        assert service.recheck(target, USER)["task"] is None


def test_missing_buyer_does_not_bypass_parent_supplier_check(engine, prepared):
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE invoice_headers SET buyer_name=NULL, buyer_name_normalized=NULL WHERE id=:id"),
            {"id": prepared.invoice_id},
        )
        connection.execute(text("UPDATE source_parent_orders SET supplier_id=NULL"))
    readiness = prepared.service.invoice(prepared.invoice_id)
    assert not readiness["ready"]
    assert readiness["reason"] == "母采购或供应商关系尚待核实"
    assert prepared.service.get(prepared.task_id)["state"] == "stale"


def test_query_outside_transaction_and_cancel_discards_late_result(prepared):
    task = query(
        prepared,
        during=lambda: prepared.world["allocations"].cancel(
            prepared.allocation_ids[0], CancelBody(reason="取消测试"), USER
        ),
    )
    assert task["state"] == "stale" and task["candidates"] is None
    assert not task["actions"]["confirm"]


def test_cancel_invalidates_frozen_plan_but_preserves_evidence(prepared):
    task = query(prepared)
    prepared.service.confirm(prepared.task_id, confirmation(task), USER)
    prepared.world["allocations"].cancel(prepared.allocation_ids[0], CancelBody(reason="撤销分配"), USER)
    task = prepared.service.get(prepared.task_id)
    assert task["state"] == "stale" and task["plan"] is not None


def test_requery_invalidates_old_confirmation(prepared):
    old = query(prepared)
    query(prepared)
    with pytest.raises(ApiError, match="版本已变化"):
        prepared.service.confirm(prepared.task_id, confirmation(old), USER)


@pytest.mark.parametrize(
    "change",
    [
        "wrong_account",
        "wrong_vendor",
        "missing_order",
        "unapproved",
        "voided",
        "other_child",
        "currency",
        "over_capacity",
    ],
)
def test_bad_candidates_cannot_be_confirmed(prepared, change):
    payload = result()
    bill = payload["purchaseOrders"][0]["bills"][0]
    if change == "wrong_account":
        payload["account"] = "other"
    if change == "wrong_vendor":
        bill["vendorId"] = "88"
    if change == "missing_order":
        payload["purchaseOrders"] = []
    if change == "unapproved":
        bill["approvalStatus"] = "1"
    if change == "voided":
        bill["voided"] = True
    if change == "other_child":
        bill["subPurchaseOrderId"] = "999"
    if change == "currency":
        bill["currencyName"] = "美元"
    if change == "over_capacity":
        bill["amounts"].update(remaining="110.00", payable="110.00", available="110.00")
    task = query(prepared, payload)
    if task["state"] == "blocked":
        assert not task["actions"]["confirm"]
    else:
        with pytest.raises(ApiError):
            prepared.service.confirm(prepared.task_id, confirmation(task), USER)


def test_target_conservation_and_duplicate_pairs(prepared):
    task = query(prepared)
    body = confirmation(task)
    for targets in [
        body.allocations[:1],
        [body.allocations[0], *body.allocations],
        [body.allocations[0].model_copy(update={"amount": "100.49"}), body.allocations[1]],
    ]:
        with pytest.raises(ApiError):
            prepared.service.confirm(prepared.task_id, body.model_copy(update={"allocations": targets}), USER)


def test_local_queue_and_actions_do_not_depend_on_source_account(prepared):
    task = query(prepared)
    with pytest.raises(ApiError) as error:
        prepared.service.confirm(prepared.task_id, confirmation(task), "service:test")
    assert error.value.status == 403
    other = TaskService(prepared.service.engine, "other")
    listing = other.list(TaskQuery())
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == str(prepared.task_id)
    assert other.invoice(prepared.invoice_id)["task"]["id"] == str(prepared.task_id)
    viewed = other.get(prepared.task_id)
    assert viewed["invoiceNo"] == task["invoiceNo"]
    assert viewed["reason"] == task["reason"]
    assert viewed["actions"] == task["actions"]
    assert not viewed["writeback"]["allowed"]
    # 切换展示环境不会修改任务归属、版本或冻结的候选。
    assert prepared.service.get(prepared.task_id) == task


def test_refresh_uses_current_connection_and_can_confirm_local_task(prepared):
    other = TaskService(prepared.service.engine, "other")
    data = result()
    data["account"] = "other"
    data["query"]["invoiceNumber"] = "26000000000000008999"
    data["registrationCheck"] = {"invoiceNumber": "26000000000000008999", "records": []}
    calls = []

    def read(criteria):
        calls.append(criteria)
        return deepcopy(data)

    gateway = VendorBillQueryService(
        SimpleNamespace(settings=SimpleNamespace(account="other"), vendor_bill_query=read)
    )
    task = other.get(prepared.task_id)
    updated = QueryService(other, gateway).refresh(prepared.task_id, task["revision"], USER)
    assert calls == [{"vendorId": "77", "purchaseOrderIds": ["100"], "invoiceNumber": "26000000000000008999"}]
    assert updated["state"] == "needs_confirmation"
    assert updated["candidates"]["account"] == "other"
    confirmed = other.confirm(prepared.task_id, confirmation(updated), USER)
    assert confirmed["state"] == "ready"
    with other.engine.connect() as connection:
        assert task_dao.get(connection, prepared.task_id)["ns_account"] == "prod"


def test_background_queue_does_not_filter_source_account(prepared):
    from backend.modules.writeback.service.queue_service import now

    with prepared.service.engine.connect() as connection:
        assert [r["id"] for r in task_dao.pending(connection, now())] == [prepared.task_id]
    task = query(prepared)
    prepared.service.confirm(prepared.task_id, confirmation(task), USER)
    with prepared.service.engine.connect() as connection:
        assert [r["id"] for r in task_dao.ready_to_write(connection)] == [prepared.task_id]


def test_visible_queue_keeps_keyword_and_state_filters(prepared):
    other = TaskService(prepared.service.engine, "other")
    assert other.list(TaskQuery(keyword="26000000000000008999"))["total"] == 1
    assert other.list(TaskQuery(keyword="not-found"))["total"] == 0
    assert other.list(TaskQuery(state="applied"))["total"] == 0


def test_queue_failure_rolls_back_matching_confirmation(engine, ns, world, monkeypatch):
    save(ns, engine, bundle([purchase()], [customs()]))
    approve(world, "CD870")
    import_invoices(world, [invoice("26000000000000008888", [INK, FLUID], remark="SUB-200")])
    target = invoice_id(engine, "26000000000000008888")
    found = proposals(world, target)

    def fail(*args, **kwargs):
        raise RuntimeError("queue failure")

    monkeypatch.setattr("backend.modules.writeback.service.queue_service.enqueue", fail)
    with pytest.raises(RuntimeError, match="queue failure"):
        confirm_groups(world, target, USER)
    # 整组通过与回写入队同一事务：入队失败时整组保持待审核
    assert {
        rows(engine, "SELECT status FROM matching_allocations WHERE id=:id", id=int(proposal.id))[0]["status"]
        for proposal in found
    } == {"proposed"}


def test_snapshot_is_immutable_and_readiness_detects_incomplete_amount(engine, prepared):
    with transaction(engine) as connection:
        before = task_dao.get(connection, prepared.task_id)["snapshot"]
        connection.execute(
            text("UPDATE matching_allocations SET amount=amount-0.01 WHERE id=:id"),
            {"id": prepared.allocation_ids[0]},
        )
        state = enqueue(connection, prepared.invoice_id, USER, tail_limit=0)
        assert not state["ready"] and "金额" in state["reason"]
    with engine.connect() as connection:
        after = connection.execute(select(tasks)).mappings().one()
        assert after["snapshot"] == before and after["state"] == "stale"


@pytest.mark.parametrize(
    "sql, reason",
    [
        ("UPDATE matching_allocations SET quantity=quantity-1 WHERE id=:id", "数量"),
        ("UPDATE matching_allocations SET verification_status='needs_review' WHERE id=:id", "复核"),
        ("UPDATE invoice_headers SET current_version_id=current_version_id+1 WHERE id=:id", "版本"),
        ("UPDATE invoice_headers SET status='void' WHERE id=:id", "正常"),
        ("UPDATE invoice_headers SET tax_amount=NULL WHERE id=:id", "税额不明"),
        ("UPDATE matching_allocations SET conversion_numerator=2 WHERE id=:id", "换算"),
    ],
)
def test_readiness_rejects_changed_versions_units_and_incomplete_invoice(engine, prepared, sql, reason):
    with engine.begin() as connection:
        connection.execute(
            text(sql), {"id": prepared.invoice_id if "invoice_headers" in sql else prepared.allocation_ids[0]}
        )
    readiness = prepared.service.invoice(prepared.invoice_id)
    assert not readiness["ready"] and reason in readiness["reason"]
    assert prepared.service.get(prepared.task_id)["state"] == "stale"


def test_zero_tax_invoice_and_bill_can_be_confirmed(engine, prepared):
    # 2026-10-28 确认：采购税额为 0 也须登记。
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE invoice_headers SET tax_amount=0 WHERE id=:id"), {"id": prepared.invoice_id}
        )
    assert prepared.service.invoice(prepared.invoice_id)["ready"]
    prepared.service.recheck(prepared.invoice_id, USER)
    payload = result()
    payload["purchaseOrders"][0]["bills"][0]["hasTax"] = False
    # 税额变化会改变审核快照，重新检查后以当前任务为准。
    current = prepared.service.invoice(prepared.invoice_id)["task"]
    task = query(SimpleNamespace(**{**vars(prepared), "task_id": current["id"]}), payload)
    done = prepared.service.confirm(task["id"], confirmation(task), USER)
    assert done["state"] == "ready"


def test_waiting_bill_and_query_failure_are_distinct(prepared):
    payload = result()
    payload["purchaseOrders"][0].update(status="NO_BILLS", bills=[])
    assert query(prepared, payload)["state"] == "waiting_bill"
    task = query(prepared, {"complete": False, "error": {"code": "QUERY_FAILED"}})
    assert task["state"] == "blocked" and task["candidates"] is None
    assert task["audit"][0]["action"] == "query_failed"


def test_automatic_only_with_exact_child_company_and_nonhistorical_snapshot(engine, prepared):
    from backend.modules.writeback.policy.plan_policy import EXACT_BASIS, automatic_targets

    query(prepared)
    with engine.connect() as connection:
        task = task_dao.get(connection, prepared.task_id)
    candidates = task["candidates"]
    assert automatic_targets(task, candidates) == (None, "")
    for source in task["snapshot"]["sources"].values():
        source["company_ns_id"] = "subsidiary:1"
    candidates["purchaseOrders"][0]["bills"][0]["subPurchaseOrderId"] = "200"
    targets, basis = automatic_targets(task, candidates)
    assert len(targets) == 2 and basis == EXACT_BASIS
    task["historical"] = True
    assert automatic_targets(task, candidates) == (None, "")


def test_single_bill_and_single_sub_order_map_directly(engine, prepared):
    from backend.modules.source.public import parent_sub_order_counts
    from backend.modules.writeback.policy.plan_policy import SINGLE_BASIS, automatic_targets

    query(prepared)
    with engine.connect() as connection:
        task = task_dao.get(connection, prepared.task_id)
        # 合成来源中母单 100 只有一张有效子采购单
        assert parent_sub_order_counts(connection, ["100"]) == {"100": 1}
    for source in task["snapshot"]["sources"].values():
        source["company_ns_id"] = "subsidiary:1"
    candidates = task["candidates"]
    # 账单未填子采购单：母单仅一张账单且仅一张子采购单时直接对应
    targets, basis = automatic_targets(task, candidates, {"100": 1})
    assert len(targets) == 2 and {t["billId"] for t in targets} == {"395762"} and basis == SINGLE_BASIS
    # 母单还有其他子采购单（可能尚未生成账单）、子单数未知，均不自动对应
    assert automatic_targets(task, candidates, {"100": 2}) == (None, "")
    assert automatic_targets(task, candidates, {}) == (None, "")
    # 母单有两张账单时须人工确认
    other = deepcopy(candidates["purchaseOrders"][0]["bills"][0])
    other.update(billId="395763", billNumber="TEST-2")
    candidates["purchaseOrders"][0]["bills"].append(other)
    assert automatic_targets(task, candidates, {"100": 1}) == (None, "")


def test_single_bill_rule_freezes_plan_after_query(engine, prepared):
    from backend.modules.writeback.policy.plan_policy import SINGLE_BASIS

    with engine.begin() as connection:
        task = task_dao.get(connection, prepared.task_id)
        snapshot = deepcopy(task["snapshot"])
        for source in snapshot["sources"].values():
            source["company_ns_id"] = "subsidiary:1"
        task_dao.change(connection, prepared.task_id, {"snapshot": snapshot}, task["updated_at"])
    done = query(prepared)
    assert done["state"] == "ready" and done["plan"]["evidence"] == SINGLE_BASIS
    assert done["plan"]["orders"][0]["billNumber"] == "TEST-BILL"


def test_bill_view_shows_order_numbers_and_subsidiary_name_not_internal_ids(engine, prepared):
    from backend.modules.writeback.vo.order_vo import candidates_view, preview_view

    [bill] = query(prepared)["candidates"]["purchaseOrders"][0]["bills"]
    # 母单号取自 NS 查询结果；账单未填子采购单、采购公司不是 subsidiary 身份时名称为空，由页面说明原因
    assert bill["purchaseOrderNo"] == "PO-100"
    assert bill["subPurchaseOrderNo"] == "" and bill["subsidiaryName"] == ""
    with engine.connect() as connection:
        task = task_dao.get(connection, prepared.task_id)
    source = next(iter(task["snapshot"]["sources"].values()))
    for row in task["snapshot"]["sources"].values():
        row["company_ns_id"] = "subsidiary:1"
    task["candidates"]["purchaseOrders"][0]["bills"][0]["subPurchaseOrderId"] = source["subpo_id"]
    [named] = candidates_view(task)["purchaseOrders"][0]["bills"]
    assert named["subPurchaseOrderNo"] == source["order_no"]
    assert named["subsidiaryName"] == source["company_name"]
    assert preview_view(task, [{"purchaseOrderId": "100"}])[0]["purchaseOrderNo"] == "PO-100"
    # NS 查询返回实际子公司名称时直接展示，不依赖采购公司是否为 subsidiary 身份（2026-11-10）
    for row in task["snapshot"]["sources"].values():
        row["company_ns_id"] = "classification:3"
    task["candidates"]["purchaseOrders"][0]["bills"][0]["subsidiaryName"] = "上海毅鑫实业有限公司"
    [actual] = candidates_view(task)["purchaseOrders"][0]["bills"]
    assert actual["subsidiaryName"] == "上海毅鑫实业有限公司"


def test_splits_across_bills_are_rejected_even_with_conserved_total(prepared):
    payload = result()
    other = deepcopy(payload["purchaseOrders"][0]["bills"][0])
    other.update(billId="395763", billNumber="TEST-2")
    payload["purchaseOrders"][0]["bills"].append(other)
    task = query(prepared, payload)
    body = confirmation(task).model_dump(mode="json")
    first = body["allocations"][0]
    first["amount"] = "50.00"
    body["allocations"].append({**first, "billId": "395763", "amount": "50.50"})
    with pytest.raises(ApiError, match="整单分配"):
        prepared.service.confirm(prepared.task_id, ConfirmPlan(**body), USER)


def test_whole_order_confirmation_freezes_one_bill_and_keeps_line_evidence(engine, prepared):
    from backend.modules.writeback.entity import requests

    task = query(prepared)
    assert len(task["orders"]) == 1
    order = task["orders"][0]
    assert order["amount"] == task["amount"] == "120.50"
    assert order["lineCount"] == 2
    body = ConfirmPlan(
        revision=task["revision"],
        requestId=uuid4(),
        confirmScope=True,
        evidence="已核实整张子采购单与账单归属",
        orders=[{"subPurchaseOrderId": order["subPurchaseOrderId"], "billId": "395762"}],
    )
    done = prepared.service.confirm(prepared.task_id, body, USER)
    assert done["state"] == "ready"
    assert len(done["plan"]["orders"]) == 1 and done["plan"]["orders"][0]["billNumber"] == "TEST-BILL"
    assert len(done["plan"]["allocations"]) == 2
    assert done["request"]["preview"][0]["amount"] == "120.50"
    assert done["request"]["preview"][0]["purchaseOrderNo"] == "PO-100"
    assert not done["writeback"]["allowed"]
    prepared.service.confirm(prepared.task_id, body, USER)
    with engine.connect() as connection:
        saved = connection.execute(select(requests)).mappings().all()
        assert len(saved) == 1
        assert saved[0]["payload"]["bills"] == [
            {"billId": "395762", "purchaseOrderId": "100", "amount": "120.50", "expectedBefore": "0.00"}
        ]
        assert saved[0]["sent_at"] is None


def test_http_routes_require_identity_and_write_needs_switch(context):
    from backend.app import create_app
    from fastapi.testclient import TestClient

    app = create_app(context.settings, context.ns, context.engine)
    with TestClient(app) as client:
        assert client.get("/api/writeback/tasks").status_code == 401
        headers = {"Authorization": f"Bearer {context.settings.service_key}"}
        response = client.get("/api/writeback/tasks?page=1&pageSize=20", headers=headers)
        assert response.status_code == 200, response.text
        assert response.json()["total"] == 0
        assert response.json()["counts"]["all"] == 0
        assert len(response.json()["states"]) == 12
        split = client.get(
            "/api/writeback/tasks?taskNo=NSWB&invoiceNo=2601&supplierName=example&parentOrderNo=PO-100",
            headers=headers,
        )
        assert split.status_code == 200 and split.json()["total"] == 0
        assert client.get("/api/writeback/tasks?group=attention", headers=headers).status_code == 200
        assert client.get("/api/writeback/tasks?group=invalid", headers=headers).status_code == 400
    paths = set(app.openapi()["paths"])
    assert "/api/writeback/tasks/{task_id}/confirm" in paths
    assert "/api/writeback/tasks/{task_id}/execute" in paths
    assert "/api/writeback/tasks/{task_id}/resolve" in paths
    # 没有通用 apply/重发入口；执行只针对已冻结请求，开关关闭时后台不写入。
    assert not any(path.startswith("/api/writeback") and "apply" in path for path in paths)
    assert app.state.writeback_prepare_worker.executor is None
