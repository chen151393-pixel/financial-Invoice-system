"""重现已审核但来源投影为空，并验证恢复、幂等、身份隔离和回滚。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial
from threading import Barrier

import pytest
from backend.app import create_events
from backend.core.errors import ApiError
from backend.modules.review.dto.customs_receipt_dto import CustomsApproveRequest, CustomsReceiptQuery
from backend.modules.review.dto.ecommerce_review_dto import EcommerceFinanceRequest, EcommerceReviewQuery
from backend.modules.review.entity.customs_approval import customs_approvals
from backend.modules.review.entity.ecommerce_finance import finance_approvals
from backend.modules.review.entity.purchase_basis import bases
from backend.modules.review.service.customs_approval_service import CustomsApprovalService
from backend.modules.review.service.customs_receipt_service import CustomsReceiptService
from backend.modules.review.service.ecommerce_review_service import EcommerceReviewService
from backend.modules.source.entity.logistics_declaration import logistics_declarations
from backend.modules.source.entity.logistics_declaration_source import logistics_declaration_sources
from backend.modules.source.entity.purchase_order import purchase_orders
from backend.modules.source.entity.purchase_order_line import purchase_order_lines
from backend.modules.source.public import (
    SourceDirectory,
    customs_origins_by_number,
    logistics_declarations_by_ids,
)
from backend.modules.task.entity import task_lines, tasks
from backend.modules.task.entity.event import events as task_events
from backend.modules.task.public import review_task_outcomes
from backend.modules.task.service.task_service import TaskService
from backend.tests.review.test_logistics_customs_match import SCOPE, insert_source
from backend.tests.review.test_logistics_customs_match import row as source_row
from backend.tests.test_customs_receipts import _import, row
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import delete, func, select, update

NUMBER = "223120260005227144"


def setup_case(engine, *, first_supplier="电商供应商1"):
    item = source_row(1, "哑铃", "套", "300", "2832.90")
    item["sources"] = [
        {
            "packingLineId": f"pack-{number}",
            "purchaseOrderNo": "PO20261211",
            "customOrderNo": "PO20261211",
            "supplier": first_supplier if number == 1 else "电商供应商2",
            "unit": "套",
            "quantity": "150",
            "allocatedQuantity": "150",
            "taxIncludedUnitPrice": "10",
            "taxIncludedAmount": "1500",
        }
        for number in (1, 2)
    ]
    with engine.begin() as connection:
        insert_source(connection, 1, rows=[item])
    return approval_case(engine)


def approval_case(engine, receipt_rows=None):
    origins = partial(customs_origins_by_number, logistics_scope=SCOPE)
    logistics = partial(logistics_declarations_by_ids, logistics_scope=SCOPE)
    events = create_events()
    receipts = CustomsReceiptService(
        engine,
        origin_reader=origins,
        logistics_reader=logistics,
        task_reader=review_task_outcomes,
        events=events,
    )
    approvals = CustomsApprovalService(engine, events, origin_reader=origins, logistics_reader=logistics)
    _import(receipts, receipt_rows or [row(NUMBER, "01", "哑铃", "套", 300, total="2832.90")])
    item = receipts.browse(CustomsReceiptQuery(businessLine="ecommerce")).items[0]
    request = CustomsApproveRequest(items=[{"id": item.id, "token": item.approval.token}])
    return receipts, approvals, request


def finance_service(approvals):
    return EcommerceReviewService(approvals.engine, SCOPE, review_task_outcomes, approvals.events)


def approve_finance(approvals, declaration_id=1, owner="finance"):
    service = finance_service(approvals)
    detail = service.detail(declaration_id)
    assert detail.finance.allowed, detail.finance.reason
    return service.approve(
        declaration_id, EcommerceFinanceRequest(token=detail.finance.token, note="已核对"), owner
    )


def count(connection, table):
    return connection.scalar(select(func.count()).select_from(table))


@pytest.mark.parametrize(
    ("title", "status", "label"),
    [
        ("  hongkong  c-b connect limited ", "not_required", "无需开票"),
        ("YESION INTERNATIONAL TRADING（HK） LIMITED", "not_required", "无需开票"),
        ("尚未确认的采购主体", "rule_pending", "待确认开票规则"),
    ],
)
def test_ecommerce_title_without_task_finishes_finance_and_cannot_recover(
    schema_engine, title, status, label
):
    receipts, approvals, request = setup_case(schema_engine)
    with schema_engine.begin() as connection:
        connection.execute(update(logistics_declarations).values(customs_title=title))
    assert approvals.approve_batch(request, "admin").approved
    detail = approve_finance(approvals)
    assert label in detail.finance.reason
    before = receipts.browse(CustomsReceiptQuery(businessLine="ecommerce")).items[0]
    assert before.approval.approved and not before.approval.allowed
    for progress in (
        before.approvalProgress,
        finance_service(approvals).listing(EcommerceReviewQuery()).items[0].approvalProgress,
    ):
        assert (progress.status, progress.label, progress.finance.status) == (status, label, "approved")
        assert not progress.taskIds and progress.nextStep == "details"
    result = approvals.approve_batch(request, "admin")
    assert not result.approved and label in result.skipped[0].reason
    with schema_engine.connect() as connection:
        assert count(connection, finance_approvals) == 1
        assert count(connection, purchase_orders) == 2
        assert count(connection, bases) == count(connection, tasks) == 0


def test_empty_projection_is_restored_and_repeat_preserves_tasks(schema_engine):
    receipts, approvals, request = setup_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    approve_finance(approvals)
    with schema_engine.connect() as connection:
        assert count(connection, logistics_declaration_sources) == 2
        assert count(connection, purchase_orders) == count(connection, tasks) == 2
        heads = connection.execute(select(tasks).order_by(tasks.c.id)).mappings().all()
        assert all(
            head["review_id"] is None
            and head["customs_declaration_id"] is None
            and head["ns_account"] is None
            and head["customs_approval_id"]
            and head["logistics_declaration_id"] == 1
            and head["source_scope"] == SCOPE
            for head in heads
        )
        assert connection.scalar(select(task_lines.c.review_line_id).limit(1)) is None
        ids = [head["id"] for head in heads]
    assert approvals.approve_batch(request, "admin").approved
    result = receipts.browse(CustomsReceiptQuery(businessLine="ecommerce", status="approved"))
    assert result.counts.approved == result.total == 1
    assert result.items[0].approvalProgress.taskIds == [str(value) for value in ids]
    service = TaskService(schema_engine, SourceDirectory(schema_engine), invoice_files_reader=lambda *_: [])
    detail = service.detail(ids[0])
    assert detail.task.declarationNumber == NUMBER
    assert detail.notification.attachments


def test_approved_without_tasks_can_recover_without_new_approval(schema_engine):
    receipts, approvals, request = setup_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    approve_finance(approvals)
    with schema_engine.begin() as connection:
        # 模拟已有采购单、任务缺失的历史断点；不删除带事件/通知的真实业务记录。
        connection.execute(delete(task_events))
        connection.execute(delete(task_lines))
        connection.execute(delete(tasks))
        connection.execute(delete(logistics_declaration_sources))
        original_approvals = count(connection, customs_approvals)
    view = receipts.browse(CustomsReceiptQuery(businessLine="ecommerce")).items[0]
    assert view.approval.approved and view.approval.allowed
    assert view.approvalProgress.status == "no_task"
    assert approvals.approve_batch(request, "admin").approved
    with schema_engine.connect() as connection:
        assert count(connection, customs_approvals) == original_approvals
        assert count(connection, purchase_orders) == 2
        assert count(connection, logistics_declaration_sources) == 2
        assert (
            connection.scalar(select(func.count()).select_from(tasks).where(tasks.c.status != "superseded"))
            == 2
        )


def test_task_failure_rolls_back_finance_only(schema_engine, monkeypatch):
    receipts, approvals, request = setup_case(schema_engine)
    from backend.modules.task.dao import task_dao

    def fail(*_):
        raise RuntimeError("isolated failure")

    assert approvals.approve_batch(request, "admin").approved
    monkeypatch.setattr(task_dao, "insert_task", fail)
    with pytest.raises(RuntimeError, match="isolated failure"):
        approve_finance(approvals)
    with schema_engine.connect() as connection:
        assert count(connection, customs_approvals) == 1
        assert count(connection, finance_approvals) == count(connection, tasks) == 0
        assert count(connection, logistics_declaration_sources) == count(connection, purchase_orders) == 2
        assert count(connection, bases) == 0
    assert receipts.browse(CustomsReceiptQuery(businessLine="ecommerce")).items[0].approval.approved


def test_source_change_refuses_overwriting_existing_purchase(schema_engine):
    _, approvals, request = setup_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    with schema_engine.begin() as connection:
        connection.execute(update(logistics_declarations).values(basis_sha256="c" * 64))
    result = approvals.approve_batch(request, "admin")
    assert result.skipped and "变化" in result.skipped[0].reason


def test_concurrent_recovery_generates_once(schema_engine):
    if schema_engine.dialect.name != "mysql":
        pytest.skip("并发恢复仅在隔离 MySQL 验证")
    _, approvals, request = setup_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    approve_finance(approvals)
    barrier = Barrier(2)

    def approve():
        barrier.wait(timeout=10)
        return approvals.approve_batch(request, "admin")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: approve(), range(2)))
    assert any(result.approved for result in results)
    with schema_engine.connect() as connection:
        assert count(connection, customs_approvals) == 1
        assert count(connection, bases) == 2
        assert count(connection, purchase_orders) == count(connection, tasks) == 2


def test_sequential_approvals_and_replay_guard(schema_engine):
    receipts, customs, request = setup_case(schema_engine)
    reader = finance_service(customs)

    def progress():
        return reader.listing(EcommerceReviewQuery()).items[0].approvalProgress

    assert progress().status == "waiting_customs" and not reader.detail(1).finance.allowed
    with pytest.raises(ApiError, match="海关审核"):
        reader.approve(1, EcommerceFinanceRequest(token="a" * 64), "finance")
    for _ in range(2):
        assert customs.approve_batch(request, "customs").approved
    assert progress().status == "waiting_finance"
    view = receipts.browse(CustomsReceiptQuery(businessLine="ecommerce")).items[0]
    assert view.approvalProgress.nextStep == "finance" and not view.approval.allowed
    with schema_engine.connect() as connection:
        assert count(connection, purchase_orders) == 2
        assert (
            count(connection, bases) == count(connection, tasks) == count(connection, finance_approvals) == 0
        )
    detail = reader.detail(1)
    assert detail.finance.allowed and all(p.contract for p in detail.lines[0].purchases)
    body = EcommerceFinanceRequest(token=detail.finance.token, note="核对通过")
    with pytest.raises(ApiError) as error:
        reader.approve(1, body, "service:job")
    assert error.value.status == 403
    with pytest.raises(ApiError, match="版本"):
        reader.approve(1, EcommerceFinanceRequest(token="b" * 64), "finance")
    result = reader.approve(1, body, "finance")
    assert (
        not result.finance.allowed
        and result.finance.approvedBy == "finance"
        and result.finance.note == "核对通过"
    )
    with pytest.raises(ApiError, match="已通过"):
        reader.approve(1, body, "finance")
    assert progress().status == "created" and len(progress().taskIds) == 2
    with schema_engine.connect() as connection:
        assert count(connection, finance_approvals) == count(connection, customs_approvals) == 1
        assert count(connection, bases) == count(connection, tasks) == 2
        assert set(connection.scalars(select(bases.c.approved_by))) == {"finance"}


def make_historical(engine):
    """仅在隔离夹具中模拟双审上线前的单审：任务与依据由海关审核冻结，没有财务记录。"""
    with engine.begin() as connection:
        connection.execute(delete(finance_approvals))
        connection.execute(update(bases).values(approved_by="customs", approved_at=datetime(2026, 12, 14)))


def ledger(engine):
    tables = (customs_approvals, bases, purchase_orders, purchase_order_lines, tasks, task_lines, task_events)
    with engine.connect() as connection:
        return [connection.execute(select(table).order_by(table.c.id)).all() for table in tables]


def test_historical_tasks_accept_manual_finance_supplement(schema_engine):
    _, customs, request = setup_case(schema_engine)
    assert customs.approve_batch(request, "customs").approved
    approve_finance(customs)
    make_historical(schema_engine)
    reader = finance_service(customs)
    service = TaskService(schema_engine, SourceDirectory(schema_engine), invoice_files_reader=lambda *_: [])

    def label(progress):
        return service.detail(int(progress.taskIds[0])).reviewRows[0].financeStatusLabel

    page = reader.listing(EcommerceReviewQuery(status="finance_supplement"))
    progress = page.items[0].approvalProgress
    assert progress.supplement and progress.finance.label == label(progress) == "历史单审"
    assert progress.status == "created" and progress.nextStep == "tasks"
    # 任务已在办理，不重复计入待审核；读取和重复海关审核都不补录财务通过。
    assert (page.counts.finance_supplement, page.counts.waiting_review) == (1, 0)
    assert page.counts.waiting_finance == page.counts.finance_approved == 0
    assert customs.approve_batch(request, "customs").approved
    with schema_engine.connect() as connection:
        assert count(connection, finance_approvals) == 0

    before = ledger(schema_engine)
    finance = reader.detail(1).finance
    assert finance.allowed and finance.supplement and "补做" in finance.reason
    with pytest.raises(ApiError) as error:
        reader.approve(1, EcommerceFinanceRequest(token=finance.token), "service:job")
    assert error.value.status == 403
    with pytest.raises(ApiError, match="版本"):
        reader.approve(1, EcommerceFinanceRequest(token="f" * 64), "finance")
    saved = reader.approve(1, EcommerceFinanceRequest(token=finance.token, note="补审"), "finance").finance
    assert not saved.allowed and saved.supplement and "已补做" in saved.reason
    assert (saved.approvedBy, saved.note) == ("finance", "补审")
    with pytest.raises(ApiError, match="已补做"):
        reader.approve(1, EcommerceFinanceRequest(token=finance.token), "finance")

    # 只新增财务审核记录；原海关审核、依据、子采购、任务和事件逐字段不变。
    assert ledger(schema_engine) == before
    with schema_engine.connect() as connection:
        assert count(connection, finance_approvals) == 1
        assert set(connection.scalars(select(bases.c.approved_by))) == {"customs"}
    page = reader.listing(EcommerceReviewQuery())
    progress = page.items[0].approvalProgress
    assert not progress.supplement and progress.finance.label == label(progress) == "已通过"
    assert (page.counts.finance_supplement, page.counts.finance_approved) == (0, 1)


def test_regular_double_approval_is_not_marked_as_supplement(schema_engine):
    _, customs, request = setup_case(schema_engine)
    assert customs.approve_batch(request, "customs").approved
    reader = finance_service(customs)
    assert not reader.detail(1).finance.supplement
    assert not reader.listing(EcommerceReviewQuery()).items[0].approvalProgress.supplement
    saved = approve_finance(customs).finance
    assert not saved.supplement and "已生成" in saved.reason


@pytest.mark.parametrize("case", ["purchase_changed", "parent_number_missing"])
def test_historical_supplement_keeps_source_checks(schema_engine, case):
    _, customs, request = setup_case(schema_engine)
    assert customs.approve_batch(request, "customs").approved
    approve_finance(customs)
    make_historical(schema_engine)
    reader = finance_service(customs)
    with schema_engine.begin() as connection:
        if case == "purchase_changed":
            connection.execute(update(purchase_order_lines).values(unit_price=11))
        else:
            snapshot = connection.scalar(select(logistics_declarations.c.snapshot))
            for source in snapshot["rows"][0]["sources"]:
                source["customOrderNo"] = ""
            connection.execute(update(logistics_declarations).values(snapshot=snapshot))
    before = ledger(schema_engine)
    finance = reader.detail(1).finance
    assert finance.allowed is (case == "purchase_changed")
    with pytest.raises(ApiError) as error:
        reader.approve(1, EcommerceFinanceRequest(token=finance.token or "f" * 64), "finance")
    assert error.value.status == 409
    assert ledger(schema_engine) == before
    with schema_engine.connect() as connection:
        assert count(connection, finance_approvals) == 0


def test_changed_purchase_rejects_open_finance_dialog(schema_engine):
    _, customs, request = setup_case(schema_engine)
    assert customs.approve_batch(request, "customs").approved
    reader = finance_service(customs)
    body = EcommerceFinanceRequest(token=reader.detail(1).finance.token)
    with schema_engine.begin() as connection:
        connection.execute(update(purchase_order_lines).values(amount=100))
    with pytest.raises(ApiError, match="版本"):
        reader.approve(1, body, "finance")
    with schema_engine.connect() as connection:
        assert count(connection, finance_approvals) == count(connection, tasks) == 0


def test_concurrent_finance_creates_once(schema_engine):
    if schema_engine.dialect.name != "mysql":
        pytest.skip("并发审核仅在隔离 MySQL 验证")
    _, customs, request = setup_case(schema_engine)
    assert customs.approve_batch(request, "customs").approved
    reader = finance_service(customs)
    body = EcommerceFinanceRequest(token=reader.detail(1).finance.token)
    barrier = Barrier(2)

    def submit(actor):
        barrier.wait(timeout=10)
        try:
            reader.approve(1, body, actor)
        except ApiError as error:
            return error.status
        return 200

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, ["finance1", "finance2"])) == [200, 409]
    with schema_engine.connect() as connection:
        assert count(connection, finance_approvals) == 1 and count(connection, tasks) == 2
