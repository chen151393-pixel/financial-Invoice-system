"""电商双审冻结、整单匹配与既有电商任务复核，使用隔离测试库。"""

import pytest
from alembic import command
from backend.core.errors import ApiError
from backend.manage import SCHEMA_INI, _config
from backend.modules.matching.dto.matching_dto import CancelBody, GroupConfirmBody
from backend.modules.review.dto.customs_receipt_dto import CustomsReceiptQuery
from backend.modules.review.entity.customs_approval import customs_approvals
from backend.modules.review.entity.ecommerce_finance import finance_approvals
from backend.modules.review.entity.purchase_basis import bases
from backend.modules.review.public import current_bases
from backend.modules.source.entity.logistics_declaration import logistics_declarations
from backend.modules.source.entity.purchase_order_line import purchase_order_lines
from backend.modules.sync.public import LogisticsSnapshotCompleted
from backend.modules.task.entity import task_lines, tasks
from backend.modules.task.service import basis_guard
from backend.tests.invoice_files import invoice
from backend.tests.review.test_ecommerce_task_recovery import NUMBER, approve_finance, count, setup_case
from backend.tests.review.test_logistics_customs_match import SCOPE
from backend.tests.test_customs_receipts import _import, row
from backend.tests.test_matching import confirm_group, group, import_invoices, invoice_id
from backend.tests.test_matching import world as world
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import rows
from backend.tests.test_task import USER
from sqlalchemy import delete, select, update


@pytest.fixture
def engine(schema_engine):
    return schema_engine


def import_ticket(engine, world):
    number = "26000000000000008361"
    ticket = invoice(number, [("哑铃", "套", "150", "1500", "0")], seller="电商供应商1")
    import_invoices(world, [ticket])
    return invoice_id(engine, number)


def test_missing_logistics_title_rolls_back(engine):
    _, approvals, request = setup_case(engine)
    with engine.begin() as connection:
        connection.execute(update(logistics_declarations).values(customs_title=""))
    result = approvals.approve_batch(request, USER)
    assert result.skipped and "抬头" in result.skipped[0].reason
    with engine.connect() as connection:
        assert (
            count(connection, customs_approvals) == count(connection, bases) == count(connection, tasks) == 0
        )


def test_one_invoice_covers_two_po_sources_in_one_order(engine, world):
    _, approvals, request = setup_case(engine)
    with engine.begin() as connection:
        snapshot = connection.scalar(select(logistics_declarations.c.snapshot))
        second = snapshot["rows"][0]["sources"][1]
        second.update(supplier="电商供应商1", purchaseOrderNo="PO20261212")
        connection.execute(update(logistics_declarations).values(snapshot=snapshot))
    number = "26000000000000008362"
    import_invoices(
        world,
        [
            invoice(
                number,
                [("哑铃", "套", "300", "3000", "0")],
                seller="电商供应商1",
                remark="PO20261211 PO20261212",
            )
        ],
    )
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    target = invoice_id(engine, number)
    assert len(group(world, target).orders) == 1
    assert len(group(world, target).allocationIds) == 2
    confirm_group(world, target, "同一供应商一张子采购单，两条来源")
    assert (
        len(rows(engine, "SELECT id FROM task_lines WHERE received_amount=1500 AND status='received'")) == 2
    )


@pytest.mark.parametrize("invoice_first", [True, False])
def test_double_approval_matching_and_cancel(engine, world, invoice_first):
    _, approvals, request = setup_case(engine)
    if invoice_first:
        target = import_ticket(engine, world)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    if not invoice_first:
        target = import_ticket(engine, world)
    found = group(world, target)
    assert found.confirm.allowed
    assert approvals.approve_batch(request, "other").approved
    assert group(world, target).id == found.id
    with engine.connect() as connection:
        approval = connection.execute(select(customs_approvals)).mappings().one()
        finance = connection.execute(select(finance_approvals)).mappings().one()
        saved = connection.execute(select(bases)).mappings().all()
        assert len(saved) == 2
        assert all(connection.scalars(select(task_lines.c.ledger_sha256)))
        assert {b["id"] for b in saved} == set(connection.scalars(select(task_lines.c.purchase_basis_id)))
        for b in saved:
            assert b["ns_account"] is b["origin_review_id"] is None
            assert b["customs_approval_id"] == approval["id"]
            assert b["approved_by"] == USER and b["approved_at"] == finance["approved_at"]
            assert b["source_refs"]["version_id"] == "v1"
            assert (b["quantity"], b["unit"], b["unit_price"], b["amount"], b["currency"]) == (
                150,
                "套",
                10,
                1500,
                "CNY",
            )
    confirm_group(world, target, "已核实电商进项票")
    assert not rows(engine, "SELECT id FROM review_records")
    # 来源带有马帮自定义单号，整票审核后按电商规则进入本地回写队列（只入队，不写 NS）
    assert len(rows(engine, "SELECT id FROM writeback_tasks")) == 1
    assert len(rows(engine, "SELECT id FROM task_tasks WHERE status='documents_incomplete'")) == 1
    assert (
        len(rows(engine, "SELECT id FROM task_lines WHERE received_amount=1500 AND received_quantity=150"))
        == 1
    )
    world["allocations"].cancel(int(found.allocationIds[0]), CancelBody(reason="录错发票"), USER)
    assert not rows(engine, "SELECT id FROM task_lines WHERE received_amount<>0 OR status<>'open'")
    assert not rows(engine, "SELECT id FROM task_tasks WHERE status<>'notify_pending'")


def test_historical_task_repair_is_idempotent_and_keeps_approval(engine):
    receipts, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    with engine.begin() as connection:
        original = list(connection.scalars(select(tasks.c.id).order_by(tasks.c.id)))
        connection.execute(update(task_lines).values(purchase_basis_id=None, ledger_sha256=None))
        connection.execute(delete(bases))
    view = receipts.browse(CustomsReceiptQuery(businessLine="ecommerce")).items[0]
    assert view.approval.allowed and view.approval.approved and view.approvalProgress.status == "no_task"
    assert "开票依据" in view.approval.reason
    assert approvals.approve_batch(request, "repair").approved
    assert approvals.approve_batch(request, "repair").approved
    with engine.connect() as connection:
        assert count(connection, customs_approvals) == 1 and count(connection, bases) == 2
        assert list(connection.scalars(select(tasks.c.id).order_by(tasks.c.id))) == original
        assert set(connection.scalars(select(bases.c.approved_by))) == {USER}
        assert all(connection.scalars(select(task_lines.c.purchase_basis_id)))
        assert all(connection.scalars(select(task_lines.c.ledger_sha256)))
    with pytest.raises(RuntimeError, match="不可丢弃"):
        command.downgrade(
            _config(SCHEMA_INI, engine.url.render_as_string(hide_password=False)),
            "0080_task_ecommerce_origins",
        )
    with engine.connect() as connection:
        assert count(connection, bases) == 2


@pytest.mark.parametrize("change", ["price", "logistics", "receipt"])
def test_changed_source_blocks_confirmation(engine, world, change):
    receipts, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    target = import_ticket(engine, world)
    proposal = group(world, target)
    assert proposal.confirm.allowed
    if change == "receipt":
        _import(receipts, [row(NUMBER, "01", "哑铃", "套", 301, total="2832.90")])
    else:
        with engine.begin() as connection:
            connection.execute(
                update(purchase_order_lines).values(unit_price=11)
                if change == "price"
                else update(logistics_declarations).values(version_id="v2", basis_version_id="v2")
            )
    with engine.connect() as connection:
        ids = list(connection.scalars(select(task_lines.c.purchase_line_id)))
        assert not any(b["allowed"] for b in current_bases(connection, ids).values())
        assert all(basis_guard.reason(connection, i) for i in connection.scalars(select(tasks.c.id)))
    with pytest.raises(ApiError):
        world["allocations"].confirm_group(
            proposal.id, GroupConfirmBody(invoiceId=str(target), note="不能绕过过期依据"), USER
        )


@pytest.mark.parametrize("change", ["logistics", "receipt"])
def test_correction_marks_confirmed_receipt_pending(engine, world, change):
    receipts, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    confirm_group(world, import_ticket(engine, world), "已核实")
    if change == "receipt":
        _import(receipts, [row(NUMBER, "01", "哑铃", "套", 301, total="2832.90")])
    else:
        with engine.begin() as connection:
            connection.execute(update(logistics_declarations).values(version_id="v2", basis_version_id="v2"))
            approvals.events.publish(connection, LogisticsSnapshotCompleted(SCOPE, 1, "1836"))
    assert (
        len(
            rows(
                engine,
                "SELECT id FROM task_lines WHERE requires_review=1 AND pending_amount=1500 AND received_amount=0",
            )
        )
        == 1
    )
    assert (
        len(
            rows(
                engine,
                "SELECT id FROM matching_allocations WHERE status='confirmed' AND verification_status='needs_review'",
            )
        )
        == 1
    )
