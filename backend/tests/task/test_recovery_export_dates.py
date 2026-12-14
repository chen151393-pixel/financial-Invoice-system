"""真实海关出口日期：跨年期限、缺失/歧义隔离、当前版本与导出一致。"""

from datetime import UTC, datetime

import pytest
from backend.modules.review.public import customs_export_dates
from backend.modules.source.entity import customs_declarations
from backend.modules.task.dto.recovery_dto import RecoveryQuery
from backend.modules.task.service.recovery_service import RecoveryService
from backend.tests.test_source_storage import bundle, customs, purchase, save
from backend.tests.test_task import app_services as app_services
from backend.tests.test_task import approve
from backend.tests.test_task import approved as approved
from backend.tests.test_task import engine as engine
from backend.tests.test_task import ns as ns
from sqlalchemy import select, text


def test_export_reader_ignores_missing_ns_reference(engine, approved):
    declaration_id = approved["customs_declaration_id"]
    with engine.connect() as connection:
        found = customs_export_dates(connection, [None, declaration_id, declaration_id])
        assert list(found) == [declaration_id]
        assert customs_export_dates(connection, [None]) == {}


@pytest.mark.parametrize("system", ["logistics", "ambiguous", "unresolved"])
def test_export_reader_checks_current_origin_and_configured_scope(engine, approved, monkeypatch, system):
    seen = []

    def origins(connection, numbers, *, logistics_scope):
        seen.append(logistics_scope)
        return {
            number: {"sourceSystem": system, "sourceId": approved["customs_declaration_id"]}
            for number in numbers
        }

    monkeypatch.setattr(
        "backend.modules.review.service.customs_export_reader.customs_origins_by_number", origins
    )
    with engine.connect() as connection:
        assert (
            customs_export_dates(
                connection, [approved["customs_declaration_id"]], logistics_scope="test-current"
            )
            == {}
        )
    assert seen == ["test-current"]


def test_export_month_controls_cross_year_due_and_overdue_boundary(engine, approved):
    with engine.begin() as connection:
        connection.execute(text("UPDATE review_customs_receipts SET export_date='2025-12-31'"))
        connection.execute(text("UPDATE review_records SET approved_at='2026-02-02 01:00:00'"))
    service = RecoveryService(engine)
    query = RecoveryQuery(month="2025-12", view="due")
    on_due = service.browse(query, datetime(2026, 1, 31, 15, 59, 59, tzinfo=UTC))
    assert on_due.cards.due.tasks == 1 and on_due.cards.overdue.tasks == 0
    assert on_due.list.items[0].dueDate == "2026-01-31"
    assert on_due.list.items[0].exportDate == "2025-12-31"
    assert on_due.list.items[0].approvedOn == "2026-02-02"
    after_due = service.browse(query, datetime(2026, 1, 31, 16, tzinfo=UTC))
    assert after_due.cards.overdue.tasks == 1
    assert after_due.list.items[0].daysLeft == -1
    assert (
        service.browse(RecoveryQuery(month="2026-02"), datetime(2026, 3, 1, tzinfo=UTC)).cards.due.tasks == 0
    )


@pytest.mark.parametrize("problem", ["missing_date", "missing_link", "unmatched", "duplicate", "inactive"])
def test_unverified_export_is_disclosed_and_never_uses_finance_or_ns_date(engine, approved, problem):
    with engine.begin() as connection:
        if problem == "missing_date":
            connection.execute(text("UPDATE review_customs_receipts SET export_date=NULL"))
        elif problem == "missing_link":
            connection.execute(text("UPDATE review_customs_receipts SET ns_declaration_id=NULL"))
        elif problem == "unmatched":
            connection.execute(text("UPDATE review_customs_receipts SET match_status='ns_duplicate'"))
        elif problem == "inactive":
            connection.execute(text("UPDATE source_customs_declarations SET is_active=0"))
        else:
            values = dict(connection.execute(select(customs_declarations)).mappings().one())
            values.pop("id")
            values.update(ns_internal_id="duplicate-recovery", record_no="CD-duplicate")
            connection.execute(customs_declarations.insert().values(**values))
    service = RecoveryService(engine)
    now = datetime(2027, 3, 15, tzinfo=UTC)
    query = RecoveryQuery(month="all", view="due")
    board = service.browse(query, now)
    assert board.unclassified.tasks == 1 and "暂未计入" in board.unclassified.reason
    assert board.cards.due.tasks == board.cards.overdue.tasks == board.list.total == 0
    assert sum(month.tasks for month in board.months) == 0
    assert not board.buyers and board.concentration.suppliers == 0
    exported = service.export(query, now)
    assert exported.count == 0 and exported.excludedTasks == 1 and "暂未计入" in exported.notice
    assert len(exported.content.splitlines()) == 1
    filtered = service.browse(RecoveryQuery(month="all", supplierName="不存在"), now)
    assert filtered.unclassified.tasks == 0


def test_current_receipt_date_changes_month_and_missing_one_keeps_valid_tasks(
    ns, engine, app_services, approved
):
    save(ns, engine, bundle([purchase("201", "871")], [customs("871")]))
    approve(app_services, "CD871")
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE review_customs_receipts SET export_date='2026-11-30' WHERE declaration_no='REAL871'")
        )
        connection.execute(
            text("UPDATE review_customs_receipts SET export_date=NULL WHERE declaration_no='REAL870'")
        )
    service = RecoveryService(engine)
    now = datetime(2027, 1, 1, tzinfo=UTC)
    board = service.browse(RecoveryQuery(month="all", view="due"), now)
    assert board.cards.due.tasks == 1 and board.unclassified.tasks == 1
    assert board.cards.due.amount == "120.50"
    assert board.list.items[0].items[0].recordNo == "CD871"
    assert board.list.items[0].exportDate == "2026-11-30"
    assert board.list.items[0].dueDate == "2026-12-31"
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE review_customs_receipts SET export_date='2026-12-01' WHERE declaration_no='REAL871'")
        )
    assert service.browse(RecoveryQuery(month="2026-11"), now).cards.due.tasks == 0
    december = service.browse(RecoveryQuery(month="2026-12", view="due"), now)
    assert december.cards.due.tasks == 1 and december.dueDate == "2027-01-31"
    assert december.cards.overdue.tasks == 0
    exported = service.export(RecoveryQuery(month="2026-12", view="due"), now)
    assert exported.count == exported.excludedTasks == 1
    assert "2026-12,上海" in exported.content and "2026-12-01" in exported.content
