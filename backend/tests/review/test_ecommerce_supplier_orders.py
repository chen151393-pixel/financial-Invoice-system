"""跨报关单办理、合同汇总、通知和整单核销使用隔离数据。"""

from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

import pytest
from backend.core.config import Settings
from backend.core.errors import ApiError
from backend.core.names import normalize_name
from backend.modules.review.dto.customs_receipt_dto import CustomsApproveRequest, CustomsReceiptQuery
from backend.modules.review.policy import ecommerce_invoicing_policy
from backend.modules.source.dao import purchase_order_dao, supplier_dao
from backend.modules.source.entity.logistics_declaration import logistics_declarations
from backend.modules.source.policy.ecommerce_contract_policy import items
from backend.modules.source.public import SourceDirectory
from backend.modules.task.dao import supplier_group_dao
from backend.modules.task.dto.delivery_dto import (
    DeliveryPreviewRequest,
    DeliveryRefreshRequest,
    DeliverySubmitRequest,
)
from backend.modules.task.dto.notification_group_dto import NotificationGroupSelection
from backend.modules.task.dto.task_dto import TaskBoardQuery
from backend.modules.task.service import basis_guard, delivery_snapshot
from backend.modules.task.service.delivery_receipt_service import DeliveryReceiptService
from backend.modules.task.service.delivery_submit_service import DeliverySubmitService
from backend.modules.task.service.notification_group_service import _members
from backend.modules.task.service.notification_service import NotificationService
from backend.modules.task.service.supplier_notification_service import SupplierNotificationService
from backend.modules.task.service.supplier_task_service import SupplierTaskService
from backend.modules.task.service.task_board_service import TaskBoardService
from backend.modules.task.service.task_service import TaskService
from backend.tests.delivery_fixtures import Channel
from backend.tests.invoice_files import invoice
from backend.tests.review.test_ecommerce_task_recovery import (
    NUMBER,
    approval_case,
    approve_finance,
    setup_case,
)
from backend.tests.review.test_logistics_customs_match import SCOPE, insert_source
from backend.tests.review.test_logistics_customs_match import row as logistics_row
from backend.tests.test_customs_receipts import _import, row
from backend.tests.test_matching import confirm_group, group, import_invoices, invoice_id
from backend.tests.test_matching import world as world
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import rows
from backend.tests.test_supplier_tasks import body
from backend.tests.test_task import USER, draft
from sqlalchemy import select, update

OTHER_BUYER_TITLE = "上海绎视数码科技有限公司"


@pytest.fixture
def engine(schema_engine):
    return schema_engine


def test_contract_rows_weighted_price_and_distinct_units():
    def line(name, unit, quantity, amount):
        return dict(
            declaration_name=name,
            unit=unit,
            quantity=quantity,
            amount=amount,
            unit_price=amount / Decimal(quantity),
        )

    result = items(
        [
            line("水杯", "个", 100, 1000),
            line("水杯", "套", 50, 1000),
            line("水杯", "个", 200, 2600),
            line("茶杯", "个", 3, 10),
        ]
    )
    assert [(r["declareName"], r["unit"], r["quantity"], r["unitPrice"], r["amount"]) for r in result] == [
        ("水杯", "个", "300", "12.00", "3600.00"),
        ("水杯", "套", "50", "20.00", "1000.00"),
        ("茶杯", "个", "3", "3.33", "10.00"),
    ]


def test_seven_declaration_lines_create_three_contracts(engine):
    declarations, receipts = [], []
    for index, (supplier, name, unit, qty, price) in enumerate(
        [
            ("甲", "水杯", "个", 100, 10),
            ("甲", "水杯", "个", 200, 13),
            ("甲", "水杯", "套", 50, 20),
            ("甲", "茶杯", "个", 100, 5),
            ("乙", "毛巾", "条", 300, 6),
            ("乙", "毛巾", "条", 200, 8),
            ("丙", "筷子", "双", 500, 2),
        ],
        1,
    ):
        item = logistics_row(index, name, unit, str(qty), str(qty))
        item["sources"] = [
            {
                "packingLineId": f"pack-{index}",
                "purchaseOrderNo": f"PO-{index}",
                "customOrderNo": f"PO-{index}",
                "supplier": supplier,
                "unit": unit,
                "quantity": str(qty * 2),
                "allocatedQuantity": str(qty),
                "taxIncludedUnitPrice": str(price),
                "taxIncludedAmount": str(price * qty * 2),
            }
        ]
        declarations.append(item)
        receipts.append(row(NUMBER, f"{index:02}", name, unit, qty, total=str(qty)))
    with engine.begin() as connection:
        insert_source(connection, 1, rows=declarations)
    _, approvals, request = approval_case(engine, receipts)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1)
    service = TaskService(engine, SourceDirectory(engine), invoice_files_reader=lambda *_: [])
    details = [service.detail(r["id"]) for r in rows(engine, "SELECT id FROM task_tasks")]
    assert len(details) == 3
    assert sum(len(d.lines) for d in details) == 7
    assert {d.task.supplier: (len(d.contractRows), Decimal(d.task.expectedAmount)) for d in details} == {
        "甲": (3, 5100),
        "乙": (1, 3400),
        "丙": (1, 1000),
    }


def approve_two(
    engine, other_title=False, same_container=False, configure=None, *, first_supplier="电商供应商1"
):
    receipts, approvals, first = setup_case(engine, first_supplier=first_supplier)
    second = "223120260005227145"
    with engine.begin() as connection:
        snapshot = connection.scalar(select(logistics_declarations.c.snapshot))
        insert_source(connection, 2, rows=snapshot["rows"], declaration_no=second)
        values = {"container_no": "1836" if same_container else "1837"}
        if other_title:
            values["customs_title"] = OTHER_BUYER_TITLE
        connection.execute(
            update(logistics_declarations).where(logistics_declarations.c.id == 2).values(**values)
        )
    assert approvals.approve_batch(first, USER).approved
    if configure:
        configure()
    approve_finance(approvals, 1)
    _import(receipts, [row(second, "01", "哑铃", "套", 300, total="2832.90")])
    result = receipts.browse(CustomsReceiptQuery(businessLine="ecommerce"))
    item = next(r for r in result.items if r.declarationNo == second)
    request = CustomsApproveRequest(items=[{"id": item.id, "token": item.approval.token}])
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 2)
    service = TaskService(engine, SourceDirectory(engine), invoice_files_reader=lambda *_: [])
    return TaskBoardService(engine, service.directory, service), SupplierTaskService(service)


@pytest.mark.parametrize("same_container", [True, False])
def test_cross_declaration_board_and_contracts(engine, same_container):
    board, groups = approve_two(engine, same_container=same_container)
    query = TaskBoardQuery(groupBy="supplier", businessLine="ecommerce")
    merged = board.browse(query)
    assert merged.total == 2
    by_number = board.browse(TaskBoardQuery(groupBy="declaration", businessLine="ecommerce", pageSize=1))
    assert by_number.total == by_number.openTotal == by_number.pages == 2
    assert {node.key: node.count for node in by_number.nodes}["notification"] == 2
    first = by_number.items[0]
    assert first.task.declarationNumber == NUMBER and first.supplierCount == 2
    assert Decimal(first.task.outstandingAmount) == 3000
    assert {member.task.supplier for member in first.members} == {"电商供应商1", "电商供应商2"}
    assert not first.notifyRecord.allowed and not first.notifyTargets
    assert all(member.notifyScopeRevision and member.notifyRecord.allowed for member in first.members)
    assert {member.task.id for member in first.members} == set(first.taskIds)
    second = board.browse(TaskBoardQuery(businessLine="ecommerce", pageSize=1, page=2)).items[0]
    assert second.task.declarationNumber != NUMBER and not set(first.taskIds).intersection(second.taskIds)
    hit = board.browse(TaskBoardQuery(businessLine="all", recordNo=NUMBER, supplierName="供应商2"))
    assert hit.total == 1 and hit.items[0].task.supplier == "电商供应商2"
    assert Decimal(hit.items[0].task.outstandingAmount) == 1500
    assert board.browse(TaskBoardQuery(businessLine="all", recordNo=NUMBER[-6:])).total == 1
    assert board.browse(TaskBoardQuery(businessLine="all", recordNo=NUMBER, supplierName="丙")).total == 0
    by_container = board.browse(TaskBoardQuery(businessLine="all", containerNo=" 836 "))
    assert by_container.total == (2 if same_container else 1)
    exact = board.browse(
        TaskBoardQuery(
            businessLine="ecommerce", declarationNo=NUMBER, containerNo="1836", supplierName="供应商2"
        )
    )
    assert exact.total == 1 and exact.items[0].task.declarationNumber == NUMBER
    assert exact.items[0].task.supplier == "电商供应商2"
    for condition in (
        {"declarationNo": NUMBER, "containerNo": "1837"},
        {"containerNo": "%"},
        {"containerNo": "PO20261211"},
    ):
        result = board.browse(TaskBoardQuery(businessLine="all", **condition))
        assert result.total == result.openTotal == 0 and not result.items
    item = merged.items[0]
    assert len(item.taskIds) == 2 and Decimal(item.task.expectedAmount) == 3000
    assert item.currentNode == "notification"
    anchor = int(item.task.id)
    detail = groups.detail(anchor)
    assert len(detail.contractRows) == 2 and len(detail.notification.attachments) == 2
    assert all(event.label == "海关审核通过，生成开票任务" for event in detail.events)
    assert "共享盘" not in detail.task.reason
    assert len(set(detail.notification.attachments)) == 2
    if same_container:
        assert all("EC-" in name for name in detail.notification.attachments)
    assert NUMBER in detail.notification.message and "海关审核" in detail.notification.message
    assert f"子采购合同文件名：{'、'.join(detail.notification.attachments)}" in detail.notification.message
    assert "归档" not in detail.notification.scopeReason
    SupplierNotificationService(groups).save_draft(anchor, body(groups, anchor), USER)
    with engine.connect() as connection:
        data = delivery_snapshot.load(connection, anchor)
        files, content = delivery_snapshot.read_files(data, None, connection)
        assert [f["filename"] for f in files] == detail.notification.attachments
        assert len(content) == 2


def test_different_titles_stay_separate(engine):
    board, _ = approve_two(engine, other_title=True)
    result = board.browse(TaskBoardQuery(groupBy="supplier", businessLine="ecommerce"))
    assert result.total == 4
    assert all(len(item.taskIds) == 1 for item in result.items)
    for mode in ("supplier", "declaration"):
        hit = board.browse(
            TaskBoardQuery(businessLine="all", groupBy=mode, companyName="绎视", containerNo="1837")
        )
        assert hit.total == (2 if mode == "supplier" else 1)
        assert all(item.task.company == "上海绎视数码科技有限公司" for item in hit.items)
    assert not board.browse(TaskBoardQuery(businessLine="all", companyName="绎视", containerNo="1836")).items


def test_legacy_exempt_task_cannot_prepare_or_send_notifications(engine, monkeypatch):
    _, approvals, request = setup_case(engine)
    title = "HONGKONG C-B CONNECT LIMITED"
    with engine.begin() as connection:
        connection.execute(update(logistics_declarations).values(customs_title=title))
    key = normalize_name(title)
    with monkeypatch.context() as legacy:
        legacy.setattr(ecommerce_invoicing_policy, "_EXEMPT", ecommerce_invoicing_policy._EXEMPT - {key})
        legacy.setitem(ecommerce_invoicing_policy._TITLES, key, title)
        assert approvals.approve_batch(request, USER).approved
        approve_finance(approvals)
    service = TaskService(engine, SourceDirectory(engine), invoice_files_reader=lambda *_: [])
    task_id = rows(engine, "SELECT id FROM task_tasks ORDER BY id")[0]["id"]
    with engine.connect() as connection:
        assert basis_guard.reason(connection, task_id) == ""
    detail = service.detail(task_id)
    assert not detail.notification.edit.allowed and "无需开票" in detail.notification.edit.reason
    with pytest.raises(ApiError, match="无需开票"):
        NotificationService(engine, service).save_draft(task_id, draft(message="旧待通知任务"), USER)
    with pytest.raises(ApiError, match="无需开票"):
        DeliverySubmitService(engine, Settings(), None, service).preview(
            task_id, DeliveryPreviewRequest(revision=1, groupRevision=1), USER
        )
    assert not rows(engine, "SELECT id FROM task_notifications")
    assert not rows(engine, "SELECT id FROM task_notification_deliveries")


def test_legacy_po_recovery_keeps_both_original_orders_and_sends_one_notice(engine):
    _, approvals, request = setup_case(engine)
    now = datetime.now(UTC).replace(tzinfo=None)
    with engine.begin() as connection:
        snapshot = connection.scalar(select(logistics_declarations.c.snapshot))
        supplier = supplier_dao.resolve_ecommerce(connection, "电商供应商1", now)
        for index, source in enumerate(snapshot["rows"][0]["sources"], 1):
            po = f"PO{index}"
            source.update(supplier="电商供应商1", purchaseOrderNo=po, customOrderNo=po)
            purchase_order_dao.insert_ecommerce_order(
                connection,
                dict(
                    ns_account=SCOPE,
                    ns_internal_id=f"ecom:1:{po}",
                    business_line="ecommerce",
                    logistics_declaration_id=1,
                    order_no=po,
                    supplier_id=supplier,
                    company_id=None,
                    currency="CNY",
                    parent_relation_status="no_parent",
                    detail_status="complete",
                    is_active=True,
                    synced_at=now,
                ),
                [
                    dict(
                        source_line_key=source["packingLineId"],
                        item_name="哑铃",
                        declaration_name="哑铃",
                        specification=snapshot["rows"][0].get("model") or None,
                        quantity=150,
                        unit="套",
                        amount=1500,
                        unit_price=10,
                        is_active=True,
                    )
                ],
                now,
            )
        connection.execute(update(logistics_declarations).values(snapshot=snapshot))
    for _ in range(2):
        assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals)
    assert [
        r["order_no"] for r in rows(engine, "SELECT order_no FROM source_purchase_orders ORDER BY id")
    ] == ["PO1", "PO2"]
    assert len(rows(engine, "SELECT id FROM task_tasks")) == 2
    service = TaskService(engine, SourceDirectory(engine), invoice_files_reader=lambda *_: [])
    board = TaskBoardService(engine, service.directory, service)
    for mode in ("supplier", "declaration"):
        result = board.browse(
            TaskBoardQuery(businessLine="ecommerce", groupBy=mode, recordNo=NUMBER, companyName="毅烁")
        )
        assert result.total == result.openTotal == 1
        item = result.items[0]
        assert item.supplierCount == 1 and len(item.members) == (0 if mode == "supplier" else 1)
        if mode == "declaration":
            (member,) = item.members
            assert member.task.orderNumbers == ["PO1", "PO2"]
            assert Decimal(member.task.outstandingAmount) == 3000
            assert len(member.notifyMemberIds) == len(member.notifyTargets) == 2
            selection = NotificationGroupSelection(
                id=member.task.id, scopeRevision=member.notifyScopeRevision, memberIds=member.notifyMemberIds
            )
            with engine.begin() as connection:
                assert [
                    str(row["id"]) for row in _members(connection, selection, "declaration")
                ] == member.notifyMemberIds
                with pytest.raises(ApiError, match="范围已变化"):
                    _members(
                        connection,
                        selection.model_copy(update={"memberIds": member.notifyMemberIds[:1]}),
                        "declaration",
                    )
        assert item.task.company == "上海毅烁供应链管理有限公司"
        assert item.task.containerNo == "1836"
        assert item.task.orderNumbers == ["PO1", "PO2"]
        assert Decimal(item.task.outstandingAmount) == 3000
    legacy = board.browse(TaskBoardQuery(businessLine="ecommerce", groupBy="supplier")).items[0]
    anchor = int(legacy.task.id)
    assert legacy.grouped and len(legacy.taskIds) == len(legacy.notifyTargets) == 2
    task = rows(engine, "SELECT supplier_id FROM task_tasks LIMIT 1")[0]
    with engine.begin() as connection:
        supplier_group_dao.insert_group(
            connection,
            {
                "supplier_id": task["supplier_id"],
                "chat_id": "wr001",
                "group_name": "上海供应商开票群",
                "owner_name": "张三",
                "owner_userid": "zhangsan",
                "enabled": True,
                "updated_by": USER,
            },
            now,
        )
    service.settings = Settings(wecom_send_enabled=True)
    groups = SupplierTaskService(service)
    before = groups.detail(anchor)
    assert len(before.notification.taskIds) == len(before.notification.attachments) == 2
    with pytest.raises(ApiError, match="统一通知"):
        NotificationService(engine, service).save_draft(anchor, draft(), USER)
    saved = SupplierNotificationService(groups).save_draft(anchor, body(groups, anchor), USER)
    channel = Channel()
    submit = DeliverySubmitService(engine, service.settings, channel, service)
    root = int(saved.notificationTaskId)
    preview = submit.preview(root, DeliveryPreviewRequest(revision=1, groupRevision=1), USER)
    assert preview.orderNumbers == ["PO1", "PO2"]
    assert [file.filename for file in preview.files] == before.notification.attachments
    result = submit.submit(
        root,
        DeliverySubmitRequest(
            revision=1, groupRevision=1, snapshotSha256=preview.snapshotSha256, requestId=uuid4().hex
        ),
        USER,
    )
    assert len(channel.uploads) == 2 and len(channel.creates) == 1
    for (name, content), order in zip(channel.uploads, preview.orderNumbers, strict=True):
        assert order in name
        with ZipFile(BytesIO(content)) as workbook:
            assert order in workbook.read("xl/worksheets/sheet1.xml").decode()
    channel.success()
    DeliveryReceiptService(engine, channel).refresh(root, DeliveryRefreshRequest(deliveryId=result.id), USER)
    assert {task["status"] for task in rows(engine, "SELECT status FROM task_tasks")} == {"awaiting_invoice"}


def test_one_invoice_covers_two_complete_orders(engine, world):
    board, _ = approve_two(engine)
    item = next(
        i
        for i in board.browse(TaskBoardQuery(groupBy="supplier", businessLine="ecommerce")).items
        if i.task.supplier == "电商供应商1"
    )
    number = "26000000000000008362"
    ticket = invoice(
        number,
        [("哑铃", "套", "300", "3000", "0")],
        seller=item.task.supplier,
        remark=" ".join(item.task.orderNumbers),
    )
    import_invoices(world, [ticket])
    target = invoice_id(engine, number)
    assert len(group(world, target).orders) == 2
    confirm_group(world, target, "同一供应商跨报关单两张子采购单")
    assert (
        len(rows(engine, "SELECT id FROM task_lines WHERE received_amount=1500 AND status='received'")) == 2
    )
