"""重现已审核但来源投影为空，并验证恢复、幂等、身份隔离和回滚。"""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Barrier

import pytest
from backend.app import create_events
from backend.modules.review.dto.customs_receipt_dto import CustomsApproveRequest, CustomsReceiptQuery
from backend.modules.review.entity.customs_approval import customs_approvals
from backend.modules.review.entity.purchase_basis import bases
from backend.modules.review.service.customs_approval_service import CustomsApprovalService
from backend.modules.review.service.customs_receipt_service import CustomsReceiptService
from backend.modules.source.entity.logistics_declaration import logistics_declarations
from backend.modules.source.entity.logistics_declaration_source import logistics_declaration_sources
from backend.modules.source.entity.purchase_order import purchase_orders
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


def setup_case(engine):
    item = source_row(1, "哑铃", "套", "300", "2832.90")
    item["sources"] = [
        {
            "packingLineId": f"pack-{number}",
            "purchaseOrderNo": "PO20261211",
            "supplier": f"电商供应商{number}",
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


def count(connection, table):
    return connection.scalar(select(func.count()).select_from(table))


def test_empty_projection_is_restored_and_repeat_preserves_tasks(schema_engine):
    receipts, approvals, request = setup_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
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


def test_task_failure_rolls_back_approval_projection_and_orders(schema_engine, monkeypatch):
    receipts, approvals, request = setup_case(schema_engine)
    from backend.modules.task.dao import task_dao

    def fail(*_):
        raise RuntimeError("isolated failure")

    monkeypatch.setattr(task_dao, "insert_task", fail)
    with pytest.raises(RuntimeError, match="isolated failure"):
        approvals.approve_batch(request, "admin")
    with schema_engine.connect() as connection:
        assert count(connection, customs_approvals) == 0
        assert count(connection, logistics_declaration_sources) == 0
        assert count(connection, purchase_orders) == 0
        assert count(connection, bases) == 0
    assert not receipts.browse(CustomsReceiptQuery(businessLine="ecommerce")).items[0].approval.approved


def test_source_change_refuses_overwriting_existing_purchase(schema_engine):
    _, approvals, request = setup_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    with schema_engine.begin() as connection:
        connection.execute(update(logistics_declarations).values(content_sha256="c" * 64))
    result = approvals.approve_batch(request, "admin")
    assert result.skipped and "变化" in result.skipped[0].reason


def test_concurrent_recovery_generates_once(schema_engine):
    if schema_engine.dialect.name != "mysql":
        pytest.skip("并发恢复仅在隔离 MySQL 验证")
    _, approvals, request = setup_case(schema_engine)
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
