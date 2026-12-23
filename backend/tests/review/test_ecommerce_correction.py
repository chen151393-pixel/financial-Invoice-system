"""电商回执或物流更正后重新双审：依据换版、生成后继任务、兼容的已收记录承接，使用隔离测试库。"""

import copy
from decimal import Decimal

import pytest
from backend.modules.review.dto.customs_receipt_dto import CustomsApproveRequest, CustomsReceiptQuery
from backend.modules.review.dto.ecommerce_review_dto import EcommerceReviewQuery
from backend.modules.review.entity.purchase_basis import bases
from backend.modules.source.entity.logistics_declaration import logistics_declarations
from backend.modules.source.entity.purchase_order_line import purchase_order_lines
from backend.modules.sync.public import LogisticsSnapshotCompleted
from backend.modules.task.entity import task_lines, tasks
from backend.tests.review.test_ecommerce_basis import import_ticket
from backend.tests.review.test_ecommerce_task_recovery import (
    NUMBER,
    approve_finance,
    finance_service,
    setup_case,
)
from backend.tests.review.test_logistics_customs_match import SCOPE
from backend.tests.test_customs_receipts import _import, row
from backend.tests.test_matching import confirm_group
from backend.tests.test_matching import world as world
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import rows
from backend.tests.test_task import USER
from sqlalchemy import select, update


@pytest.fixture
def engine(schema_engine):
    return schema_engine


def change_logistics(engine, approvals, *, price=None, custom_order_no=None):
    """模拟物流整轮发布新版本：可选修改两条来源的含税单价与金额，或补填自定义单号。"""
    with engine.begin() as connection:
        snapshot = copy.deepcopy(connection.scalar(select(logistics_declarations.c.snapshot)))
        for source in snapshot["rows"][0]["sources"]:
            if price is not None:
                source["taxIncludedUnitPrice"] = str(price)
                source["taxIncludedAmount"] = str(price * 150)
            if custom_order_no is not None:
                source["customOrderNo"] = custom_order_no
        connection.execute(
            update(logistics_declarations).values(
                version_id="v2",
                content_sha256="d" * 64,
                basis_version_id="v2",
                basis_sha256="d" * 64,
                snapshot=snapshot,
            )
        )
        approvals.events.publish(connection, LogisticsSnapshotCompleted(SCOPE, 1, "1836"))


def approve_customs(receipts, approvals):
    item = receipts.browse(CustomsReceiptQuery(businessLine="ecommerce")).items[0]
    request = CustomsApproveRequest(items=[{"id": item.id, "token": item.approval.token}])
    result = approvals.approve_batch(request, USER)
    assert result.approved, result.skipped and result.skipped[0].reason


def line_ids(engine):
    with engine.connect() as connection:
        return sorted(connection.scalars(select(purchase_order_lines.c.id)))


def task_rows(engine):
    with engine.connect() as connection:
        return [dict(r) for r in connection.execute(select(tasks).order_by(tasks.c.id)).mappings()]


def test_receipt_correction_after_finance_creates_successors_and_carries_receipts(engine, world):
    receipts, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    confirm_group(world, import_ticket(engine, world), "已核实")
    original = task_rows(engine)
    lines_before = line_ids(engine)

    _import(receipts, [row(NUMBER, "01", "哑铃", "套", 301, total="2832.90")])
    approve_customs(receipts, approvals)
    detail = finance_service(approvals).detail(1)
    assert detail.finance.allowed, detail.finance.reason
    approve_finance(approvals, 1, USER)

    current = task_rows(engine)
    old_ids = {task["id"] for task in original}
    assert {task["status"] for task in current if task["id"] in old_ids} == {"superseded"}
    successors = [task for task in current if task["id"] not in old_ids]
    assert len(successors) == 2
    # 后继任务按承接的收票推进：已收齐的待回签，未收票的待通知
    assert sorted(t["status"] for t in successors) == ["documents_incomplete", "notify_pending"]
    assert all(task["predecessor_task_ids"] and task["review_revision"] == 2 for task in successors)
    # 子采购行身份不变，依据按行换版：旧依据保留为 superseded，新依据有效
    assert line_ids(engine) == lines_before
    with engine.connect() as connection:
        statuses = sorted(connection.scalars(select(bases.c.status)))
    assert statuses == ["active", "active", "superseded", "superseded"]
    # 收票口径兼容：原分配承接到新依据，后继任务行计入有效收票，不再待复核
    received = rows(
        engine,
        "SELECT l.received_amount, l.requires_review FROM task_lines l JOIN task_tasks t ON t.id = l.task_id "
        "WHERE t.status <> 'superseded' AND l.received_amount > 0",
    )
    assert [(Decimal(r["received_amount"]), bool(r["requires_review"])) for r in received] == [
        (Decimal(1500), False)
    ]
    assert (
        len(
            rows(
                engine,
                "SELECT id FROM matching_allocations WHERE status='confirmed' AND verification_status='valid'",
            )
        )
        == 1
    )


def test_logistics_price_correction_before_finance_updates_lines_in_place(engine):
    receipts, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    lines_before = line_ids(engine)

    change_logistics(engine, approvals, price=11)
    approve_customs(receipts, approvals)
    assert line_ids(engine) == lines_before
    with engine.connect() as connection:
        amounts = sorted(connection.scalars(select(purchase_order_lines.c.amount)))
    assert amounts == [Decimal(1650), Decimal(1650)]
    assert task_rows(engine) == []

    approve_finance(approvals, 1, USER)
    with engine.connect() as connection:
        expected = sorted(connection.scalars(select(task_lines.c.expected_amount)))
    assert expected == [Decimal(1650), Decimal(1650)]
    assert [task["review_revision"] for task in task_rows(engine)] == [1, 1]


def test_logistics_price_correction_after_receipt_keeps_occupancy_and_new_amount(engine, world):
    receipts, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    confirm_group(world, import_ticket(engine, world), "已核实")

    change_logistics(engine, approvals, price=11)
    # 更正后、重新审核前：旧依据失效，已收记录保留占用并转待复核
    assert rows(engine, "SELECT id FROM task_lines WHERE requires_review=1 AND pending_amount=1500")
    approve_customs(receipts, approvals)
    approve_finance(approvals, 1, USER)

    successor = rows(
        engine,
        "SELECT l.expected_amount, l.received_amount, l.requires_review FROM task_lines l "
        "JOIN task_tasks t ON t.id = l.task_id WHERE t.status <> 'superseded' ORDER BY l.purchase_line_id",
    )
    assert [(Decimal(r["expected_amount"]), Decimal(r["received_amount"])) for r in successor] == [
        (Decimal(1650), Decimal(1500)),
        (Decimal(1650), Decimal(0)),
    ]
    assert not any(r["requires_review"] for r in successor)
    # 重复提交同一版本不再生成任务
    detail = finance_service(approvals).detail(1)
    assert not detail.finance.allowed
    assert len([task for task in task_rows(engine) if task["status"] != "superseded"]) == 2


def test_missing_custom_order_number_blocks_finance_until_logistics_fills_it(engine):
    receipts, approvals, request = setup_case(engine)
    with engine.begin() as connection:
        snapshot = copy.deepcopy(connection.scalar(select(logistics_declarations.c.snapshot)))
        for source in snapshot["rows"][0]["sources"]:
            source.pop("customOrderNo", None)
        connection.execute(update(logistics_declarations).values(snapshot=snapshot))
    assert approvals.approve_batch(request, USER).approved

    service = finance_service(approvals)
    detail = service.detail(1)
    assert not detail.finance.allowed
    assert "马帮自定义单号" in detail.finance.reason and "pack-1" in detail.finance.reason
    page = service.listing(EcommerceReviewQuery(status="anomaly"))
    assert [item.declarationNo for item in page.items] == [NUMBER]
    assert "马帮自定义单号" in page.items[0].anomalyReason

    change_logistics(engine, approvals, custom_order_no="PO20261211")
    approve_customs(receipts, approvals)
    approve_finance(approvals, 1, USER)
    assert len([task for task in task_rows(engine) if task["status"] != "superseded"]) == 2
