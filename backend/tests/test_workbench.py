"""工作台：真实业务链路、全量筛选导出、币种日期口径和只读认证。"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from backend.app import create_app
from backend.core.config import load_settings
from backend.modules.matching.dto.workbench_dto import WorkbenchQuery
from backend.modules.matching.policy.workbench_flow import funnel, node_distribution
from backend.modules.matching.policy.workbench_kpis import kpis
from backend.modules.matching.policy.workbench_reports import (
    BUSINESS_ZONE,
    monthly_receipts,
    supplier_ranking,
)
from backend.modules.matching.service.workbench_service import WorkbenchService
from backend.modules.review.dto.ecommerce_review_dto import EcommerceReviewQuery
from backend.modules.review.entity.ecommerce_finance import finance_approvals
from backend.tests.documents_ready import complete_documents
from backend.tests.invoice_files import invoice
from backend.tests.matching_helpers import confirm_groups
from backend.tests.review.test_ecommerce_task_recovery import (
    approval_case,
    approve_finance,
    finance_service,
    setup_case,
)
from backend.tests.review.test_logistics_customs_match import SCOPE
from backend.tests.test_matching import FLUID, INK, import_invoices, invoice_id, proposals
from backend.tests.test_matching import engine as engine
from backend.tests.test_matching import ns as ns
from backend.tests.test_matching import reviewed as reviewed
from backend.tests.test_matching import world as world
from backend.tests.test_source_storage import ACCOUNT, bundle, customs, purchase, save
from backend.tests.test_task import USER, approve
from fastapi.testclient import TestClient
from sqlalchemy import delete, event, text


@pytest.fixture
def october_clock(monkeypatch):
    # 这三项业务链用例的来源和发票夹具属于 2026 年 9／10 月，固定报表时钟避免跨月失效。
    class OctoberDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            instant = cls(2026, 10, 19, 12, tzinfo=UTC)
            return instant.astimezone(tz) if tz is not None else instant.replace(tzinfo=None)

    monkeypatch.setattr("backend.modules.matching.service.workbench_service.datetime", OctoberDateTime)


def read(engine, **values):
    return WorkbenchService(engine).read(WorkbenchQuery(**values))


def test_empty_auth_validation_and_export(engine, env):
    app = create_app(load_settings(env), engine=engine)
    with TestClient(app) as client:
        auth = {"Authorization": "Bearer " + env["SERVICE_API_KEY"]}
        for suffix in ("query", "export"):
            path = "/api/matching/workbench/" + suffix
            assert client.post(path, json={}).status_code == 401
            assert client.post(path, json={"pageSize": 0}, headers=auth).status_code == 400
            assert client.post(path, json={"kind": "fake"}, headers=auth).status_code == 400
            result = client.post(path, json={}, headers=auth)
            assert result.status_code == 200, result.text
        result = read(engine)
        assert result.counts.all == 0 and result.items == []
        assert result.funnel.completionRate is None and result.nodes.total == 0
        assert [k.key for k in result.kpis] == ["expected", "received", "outstanding", "review", "notify"]


def test_review_to_task_to_receipt_and_version_review(engine, ns, world, october_clock):
    save(ns, engine, bundle([purchase()], [customs("870")]))
    save(ns, engine, bundle([], [customs("880")]))  # 未出库：无子采购单，拉取时跳过
    initial = read(engine)
    assert initial.counts.review == 1
    assert [row.title for row in initial.items] == ["CD870"]
    assert initial.items[0].statusLabel == "待财务核对"
    assert all(row.amount is None for row in initial.items)
    approve(world, "CD870")
    complete_documents(engine)  # 完结需资料齐全；本测试关注收票与工作台计数
    result = read(engine)
    assert (result.counts.review, result.counts.task) == (0, 1)
    assert Decimal(next(row.amount for row in result.items if row.kind == "task")) == Decimal("120.5")
    number = "26000000000000009901"
    import_invoices(world, [invoice(number, [INK, FLUID], remark="SUB-200")])
    result = read(engine)
    assert result.counts.matching == 1 and result.counts.reverify == 0
    assert proposals(world, invoice_id(engine, number))
    confirm_groups(world, invoice_id(engine, number), USER)
    result = read(engine)
    assert result.counts.matching == result.counts.task == 0
    received = next(k for k in result.kpis if k.key == "received")
    assert (
        Decimal(received.value) == Decimal("120.5") and received.hint == "本月开票 1 张正常进项票（含未匹配）"
    )
    # 应开归属报关单创建的 9 月，收票归属发票开票的 10 月，不受任务生成日期影响。
    steps = result.funnel.steps
    assert [(step.key, step.count) for step in steps][-1] == ("completed", 1)
    # 未登记通知即收票完结：已通知按发送记录为 0，单列"未通知即收票"，后续通过率不受影响
    assert [step.count for step in steps] == [1, 1, 1, 0, 1, 1] and steps[1].rate == "100.0"
    assert [(s.key, s.count) for s in steps[3].stuck] == [("notification_skipped", 1)]
    assert steps[4].rate == "100.0"
    assert result.funnel.completionRate == "100.0" and result.nodes.total == 0
    current = result.monthly[-1]
    assert (Decimal(current.expected), Decimal(current.received), current.percent) == (
        Decimal("0"),
        Decimal("120.5"),
        None,
    )
    assert Decimal(result.monthly[-2].expected) == Decimal("120.5")
    assert result.queue.all == 0
    import_invoices(world, [invoice(number, [INK, FLUID], remark="SUB-200 换版")])
    result = read(engine)
    assert result.counts.reverify == result.counts.matching == 1
    assert result.counts.task == 1
    # 发票换版导致待复核，不影响正常票面收票统计。
    assert Decimal(next(k for k in result.kpis if k.key == "received").value) == Decimal("120.5")


def test_filters_pagination_and_full_export(engine, ns, world, reviewed):
    save(ns, engine, bundle([purchase("210", "890")], [customs("890")]))
    save(ns, engine, bundle([], [customs("880")]))
    service = WorkbenchService(engine)
    first = read(engine, pageSize=1)
    second = read(engine, pageSize=1, page=2)
    assert first.total == 2 and first.pages == 2 and first.items[0].key != second.items[0].key
    assert read(engine, pageSize=1, page=100).page == 2
    assert read(engine, account="missing").total == 0
    assert read(engine, account=ACCOUNT).total == 2
    filtered = read(engine, keyword="SUB-200", kind="task")
    assert filtered.total == 1 and filtered.counts.all == 2 and filtered.filteredCounts.all == 1
    assert read(engine, keyword="%_").total == 0
    exported = service.read(WorkbenchQuery(pageSize=1, page=2), export=True)
    assert exported["count"] == 2 and "CD870" in exported["content"] and "CD890" in exported["content"]
    assert "CD880" not in exported["content"]
    assert service.read(WorkbenchQuery(keyword="SUB-200"), export=True)["count"] == 1


def test_workbench_ecommerce_and_trade_tasks_with_and_without_ns_account(engine, env, reviewed):
    setup_case(engine)
    _, approvals, request = approval_case(engine)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1)
    app = create_app(load_settings(env), engine=engine)
    auth = {"Authorization": "Bearer " + env["SERVICE_API_KEY"]}
    with TestClient(app) as client:
        path = "/api/matching/workbench"
        response = client.post(f"{path}/query", json={"kind": "task"}, headers=auth)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["accounts"] == [ACCOUNT]
        assert sorted(item["account"] for item in result["items"]) == ["", "", ACCOUNT]
        assert sorted(row["account"] for row in result["suppliers"]) == ["", "", ACCOUNT]
        filtered = client.post(f"{path}/query", json={"account": ACCOUNT, "kind": "task"}, headers=auth)
        assert filtered.status_code == 200 and filtered.json()["total"] == 1
        exported = client.post(f"{path}/export", json={"kind": "task"}, headers=auth)
        assert exported.status_code == 200 and exported.json()["count"] == 3


def test_scoped_cards_follow_finance_status_without_loading_review_details(engine, reviewed):
    _, approvals, request = setup_case(engine)
    service = WorkbenchService(engine, logistics_scope=SCOPE)
    finance = finance_service(approvals)

    def cards(line):
        result = service.read(WorkbenchQuery(), business_line=line)
        assert [k.key for k in result.kpis] == ["expected", "received", "outstanding", "review", "notify"]
        assert all(len(k.series) == 6 and "None" not in k.hint for k in result.kpis)
        assert result.kpis[0].value == result.monthly[-1].expected
        assert result.kpis[1].value == result.monthly[-1].received
        assert result.queue is None
        return {k.key: k.value for k in result.kpis}

    assert cards("ecommerce")["review"] == "0"
    assert approvals.approve_batch(request, USER).approved
    statements = []

    def capture(conn, cursor, statement, *args):
        statements.append(statement.lower())

    event.listen(engine, "before_cursor_execute", capture)
    try:
        pending = cards("ecommerce")
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert len(statements) <= 7
    assert all("snapshot" not in sql and "review_customs_receipt_lines" not in sql for sql in statements)
    assert int(pending["review"]) == finance.listing(EcommerceReviewQuery()).counts.waiting_finance == 1
    assert cards("trade")["review"] == "0"
    other = WorkbenchService(engine, logistics_scope="different")
    assert other.read(WorkbenchQuery(), business_line="ecommerce").kpis[3].value == "0"

    approve_finance(approvals)
    ecommerce, trade = cards("ecommerce"), cards("trade")
    assert ecommerce["review"] == "0" and ecommerce["notify"] == "2"
    assert Decimal(ecommerce["expected"]) == Decimal("3000")
    assert Decimal(trade["expected"]) == Decimal("120.5")
    # 模拟旧单审版本，已有完整任务时不应重新计为待财审。
    with engine.begin() as connection:
        connection.execute(delete(finance_approvals))
    assert cards("ecommerce")["review"] == "0"


def test_monthly_receipts_by_declaration_creation_month_cny_only():
    today = datetime(2026, 10, 19).date()
    base = {
        "created_at": datetime(2026, 10, 29),
        "declaration_created_at": datetime(2026, 9, 30, 16),
        "currency": "CNY",
        "received": Decimal("40"),
    }
    rows = [
        {**base, "expected": Decimal("100")},
        {**base, "expected": None},  # 应开缺失：不计入金额，另计张数
        {**base, "currency": "USD", "expected": Decimal("999")},  # 非人民币不混入
        {
            **base,
            "declaration_created_at": datetime(2026, 9, 30, 15, 59),
            "expected": Decimal("50"),
        },  # 北京时间 9 月
        {**base, "declaration_created_at": None, "expected": Decimal("888")},  # 缺日期不回退
        {**base, "declaration_created_at": datetime(2026, 4, 1), "expected": Decimal("999")},
    ]
    rows = [{**row, "ns_account": "A", "purchase_order_id": index} for index, row in enumerate(rows)]
    rows.append(rows[0])  # 同月重复关联不重复累计。
    receipts = [
        {"date": date(2026, 10, 31), "gross": Decimal("40"), "count": 2},
        {"date": date(2026, 9, 30), "gross": Decimal("70"), "count": 1},
        {"date": date(2026, 4, 30), "gross": Decimal("999"), "count": 1},
    ]
    months = monthly_receipts(rows, receipts, today)
    assert [item["month"] for item in months][0] == "2026-05" and len(months) == 6
    october, september = months[-1], months[-2]
    assert (october["expected"], october["received"], october["percent"], october["unknownTasks"]) == (
        "100",
        "40",
        "40.0",
        1,
    )
    assert september["expected"] == "50" and months[0]["percent"] is None
    assert september["received"] == "70" and september["percent"] == "140.0"
    assert october["invoiceCount"] == 2
    no_tasks = monthly_receipts([], receipts, today)[-1]
    assert no_tasks["received"] == "40" and no_tasks["percent"] is None


def test_expected_uses_source_creation_date_and_reports_missing_dates(engine, world, reviewed, october_clock):
    with engine.begin() as connection:
        connection.execute(text("UPDATE task_tasks SET created_at = '2026-04-01 00:00:00'"))
        connection.execute(
            text("UPDATE source_customs_declarations SET ns_created_at = '2026-09-30 16:00:00'")
        )
    result = read(engine)
    assert Decimal(result.monthly[-1].expected) == Decimal("120.5")
    assert result.unknownExpectedDates == 0
    assert (
        next(k for k in result.kpis if k.key == "expected").hint
        == "本月报关关联 1 张子采购单（含待审核，已去重）"
    )
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE source_customs_declarations SET ns_created_at = '2026-09-30 15:59:59'")
        )
    moved = read(engine)
    assert Decimal(moved.monthly[-2].expected) == Decimal("120.5")
    assert Decimal(moved.monthly[-1].expected) == 0
    assert read(engine, account="missing").unknownExpectedDates == 0
    with engine.begin() as connection:
        connection.execute(text("UPDATE source_customs_declarations SET ns_created_at = NULL"))
    missing = read(engine)
    assert missing.unknownExpectedDates == 1 and all(Decimal(m.expected) == 0 for m in missing.monthly)
    with engine.begin() as connection:
        connection.execute(text("UPDATE task_tasks SET status = 'superseded'"))
    assert read(engine).unknownExpectedDates == 1  # 任务被替代不影响来源应开。


def test_expected_includes_pending_orders_and_deduplicates_without_using_task_or_line_totals(
    engine, ns, world, october_clock
):
    save(ns, engine, bundle([purchase()], [customs("870")]))
    save(ns, engine, bundle([purchase("201", "871")], [customs("871")]))
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE source_customs_declarations SET ns_created_at = '2026-09-30 16:00:00'")
        )
        # 同一子单关联第二张报关单，且每张单已有多个行级关联。
        connection.execute(
            text("""
            INSERT INTO source_customs_purchase_links
                (customs_declaration_id, purchase_order_id, evidence, status, synced_at, created_at, updated_at)
            SELECT d.id, p.id, 'ns_reference', 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            FROM source_customs_declarations d, source_purchase_orders p
            WHERE d.record_no = 'CD871' AND p.order_no = 'SUB-200'
        """)
        )
    pending = read(engine)
    assert pending.counts.review == 2 and pending.counts.task == 0
    assert Decimal(pending.monthly[-1].expected) == Decimal("241")
    assert pending.monthly[-1].orderCount == 2
    assert Decimal(next(k for k in pending.kpis if k.key == "expected").value) == Decimal("241")
    approve(world, "CD870")
    assert Decimal(read(engine).monthly[-1].expected) == Decimal("241")
    with engine.begin() as connection:
        # 应开取实时单头含税合计；明细和已冻结任务仍为 120.50，不能重复叠加。
        connection.execute(
            text("UPDATE source_purchase_orders SET total_amount = 8502 WHERE order_no = 'SUB-200'")
        )
    assert Decimal(read(engine).monthly[-1].expected) == Decimal("8622.5")
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE source_purchase_orders SET total_amount = NULL WHERE order_no = 'SUB-200'")
        )
    missing = read(engine).monthly[-1]
    assert Decimal(missing.expected) == Decimal("120.5") and missing.unknownTasks == 1
    assert read(engine, account="missing").monthly[-1].orderCount == 0
    with engine.begin() as connection:
        connection.execute(text("UPDATE source_purchase_orders SET is_active = 0 WHERE order_no = 'SUB-200'"))
        connection.execute(text("UPDATE source_customs_purchase_links SET status = 'stale'"))
    assert read(engine).monthly[-1].orderCount == 0


def test_expected_monthly_dedup_keeps_accounts_and_months_separate():
    base = dict(
        ns_account="A",
        purchase_order_id=1,
        currency="CNY",
        expected=Decimal("0.123456"),
        declaration_created_at=datetime(2026, 9, 30, 16),
    )
    rows = [
        base,
        base,
        {**base, "ns_account": "B"},
        {**base, "declaration_created_at": datetime(2026, 9, 1)},
        {**base, "purchase_order_id": 2, "currency": "USD", "expected": Decimal("999")},
        {**base, "purchase_order_id": 3, "expected": None},
    ]
    result = monthly_receipts(rows, [], date(2026, 10, 30))
    assert result[-1]["expected"] == "0.246912" and result[-1]["orderCount"] == 3
    assert result[-1]["unknownTasks"] == 1
    assert result[-2]["expected"] == "0.123456" and result[-2]["orderCount"] == 1


def test_receipt_totals_use_invoice_date_all_normal_cny_including_unmatched(engine, world):
    numbers = [f"260000000000000098{i:02d}" for i in range(1, 8)]
    import_invoices(
        world,
        [
            invoice(numbers[0], [INK]),
            invoice(numbers[1], [FLUID]),
            invoice(numbers[2], [INK], status="作废"),
            invoice(numbers[3], [INK], status="已被红冲"),
            invoice(numbers[4], [("退货", "个", "-1", "-10.00", "-1.30")]),
            invoice(numbers[5], [INK]),
            invoice(numbers[6], [INK]),
        ],
    )
    # 无任务、无有效匹配；全部正常人民币票也应计入。测试日期取服务当前月份。
    current = datetime.now(UTC).astimezone(BUSINESS_ZONE).date().replace(day=1)
    previous = current - timedelta(days=1)
    future = date(current.year + (current.month == 12), current.month % 12 + 1, 1)
    with engine.begin() as connection:
        connection.execute(text("UPDATE invoice_headers SET invoice_date = :date"), {"date": current})
        connection.execute(
            text("UPDATE invoice_headers SET invoice_date = :date WHERE invoice_no = :number"),
            {"date": previous, "number": numbers[1]},
        )
        connection.execute(
            text("UPDATE invoice_headers SET currency = 'USD' WHERE invoice_no = :number"),
            {"number": numbers[5]},
        )
        connection.execute(
            text("UPDATE invoice_headers SET invoice_date = :date WHERE invoice_no = :number"),
            {"date": future, "number": numbers[6]},
        )
    result = read(engine)
    assert Decimal(result.monthly[-1].received) == Decimal("100.50")
    assert result.monthly[-1].invoiceCount == 1 and result.monthly[-1].percent is None
    assert Decimal(result.monthly[-2].received) == Decimal("20.00")
    received = next(k for k in result.kpis if k.key == "received")
    assert Decimal(received.value) == Decimal("100.50")
    assert received.label == "本月收票金额" and "含未匹配" in received.hint
    # 收票属于全部入库票据，不随 NS 任务账套筛选变化。
    assert read(engine, account="missing").monthly[-1].received == result.monthly[-1].received


def test_ranking_does_not_mix_currencies_or_partial_unknown_totals():
    base = {
        "status": "documents_pending",
        "ns_account": "A",
        "supplier_id": 1,
        "supplier": "供应商",
        "currency": "CNY",
        "outstanding": Decimal("0.1"),
    }
    base["waiting_days"] = 3
    result, unknown = supplier_ranking(
        [
            base,
            {**base, "outstanding": Decimal("0.2")},
            {**base, "currency": "USD", "outstanding": Decimal("10")},
            {**base, "supplier_id": 2, "outstanding": None},
            {**base, "supplier_id": 2, "outstanding": Decimal("100")},
            {**base, "status": "completed", "outstanding": Decimal("1000")},
        ]
    )
    assert unknown == 1
    assert [(row["currency"], row["amount"]) for row in result] == [("CNY", "0.3"), ("USD", "10")]
    assert result[0]["longestDays"] == 3 and not result[0]["overdue"]


def test_source_changes_return_to_review(engine, ns, world, reviewed):
    assert read(engine).counts.review == 0
    save(ns, engine, bundle([purchase(amounts=("200", "20"))], [customs("870")]))
    assert read(engine).counts.review == 1


def test_export_treats_external_names_as_text(engine, ns):
    from backend.modules.matching.service.workbench_service import export_csv

    save(ns, engine, bundle([purchase()], [customs("870")]))
    item = read(engine).items[0].model_copy(update={"party": ' =HYPERLINK("https://example.invalid")'})
    content = export_csv([item])["content"]
    assert "' =HYPERLINK" in content


def test_funnel_counts_positions_and_stuck_breakdown():
    from collections import Counter

    positions = Counter(
        pending_review=16, documents=6, notification=11, invoices=27, comparison=5, completion=8, done=54
    )
    result = funnel(positions)
    steps = result["steps"]
    assert [step["count"] for step in steps] == [127, 111, 105, 94, 67, 54]
    assert steps[0]["rate"] is None and steps[1]["rate"] == "87.4"
    assert [(s["key"], s["count"]) for s in steps[1]["stuck"]] == [("pending_review", 16)]
    assert [(s["label"], s["count"]) for s in steps[-1]["stuck"]] == [("部分收票", 5), ("待补资料", 8)]
    assert result["completionRate"] == "42.5"
    empty = funnel(Counter())
    assert empty["completionRate"] is None and all(step["rate"] is None for step in empty["steps"])


def test_funnel_notified_counts_send_records_only():
    from collections import Counter

    from backend.modules.matching.policy.workbench_flow import declaration_positions

    class Everything:
        def declaration(self, row):
            return True

    tasks = [
        {"customs_declaration_id": 1, "node": "done", "notified": False},
        {"customs_declaration_id": 2, "node": "comparison", "notified": True},
        {"customs_declaration_id": 2, "node": "done", "notified": False},
        {"customs_declaration_id": 3, "node": "notification", "notified": False},
        {"customs_declaration_id": 4, "node": "invoices", "notified": True},
    ]
    positions, none = declaration_positions(
        [{"id": key} for key in (1, 2, 3, 4)], set(), tasks, Everything(), lambda row: True
    )
    assert none == 0 and positions["notification_skipped"] == 2
    steps = funnel(positions)["steps"]
    assert [step["count"] for step in steps] == [4, 4, 4, 1, 2, 1]
    assert [(s["key"], s["count"]) for s in steps[3]["stuck"]] == [
        ("notification", 1),
        ("notification_skipped", 2),
    ]
    assert steps[4]["rate"] == "66.7"  # 相对按位置越过通知的 3 张，而非已通知的 1 张
    assert funnel(Counter(done=1, notification_skipped=1))["completionRate"] == "100.0"


def test_node_distribution_excludes_completed_tasks():
    tasks = [{"node": "invoices"}] * 3 + [{"node": "documents"}, {"node": "done"}]
    result = node_distribution(tasks)
    assert result["total"] == 4
    shares = {row["key"]: (row["count"], row["percent"]) for row in result["nodes"]}
    assert shares["invoices"] == (3, "75.0") and shares["completion"] == (0, "0.0")
    assert "done" not in shares


def test_kpis_month_change_outstanding_and_counts():
    today = datetime(2026, 10, 19).date()
    monthly = [
        {"month": m, "expected": e, "received": r, "percent": p, "invoiceCount": 1, "orderCount": 4}
        for m, e, r, p in (
            ("2026-05", "0", "0", None),
            ("2026-06", "0", "0", None),
            ("2026-07", "0", "0", None),
            ("2026-08", "0", "0", None),
            ("2026-09", "200", "100", "50.0"),
            ("2026-10", "250", "50", "20.0"),
        )
    ]
    base = {
        "created_at": datetime(2026, 10, 2),
        "declaration_created_at": datetime(2026, 10, 2),
        "currency": "CNY",
        "status": "awaiting_invoice",
        "node": "invoices",
        "ns_account": "A",
        "supplier_id": 1,
        "outstanding": Decimal("30"),
        "waiting_days": 17,
    }
    tasks = [
        base,
        {**base, "supplier_id": 2, "outstanding": None, "node": "notification", "waiting_days": 2},
        {**base, "node": "documents", "status": "documents_pending"},
        {**base, "status": "completed", "node": "done", "outstanding": Decimal("0")},
        {**base, "currency": "USD", "outstanding": Decimal("999")},
    ]
    reviews = [{"changed": True, "ns_created_at": datetime(2026, 9, 3)}, {"changed": False}]
    found = {k["key"]: k for k in kpis(monthly=monthly, tasks=tasks, reviews=reviews, today=today)}
    assert found["expected"]["delta"] == "较上月 +25.0%" and found["expected"]["direction"] == "up"
    assert found["expected"]["hint"] == "本月报关关联 4 张子采购单（含待审核，已去重）"
    assert found["received"]["delta"] == "收票／应开比 20.0%"
    assert found["received"]["hint"] == "本月开票 1 张正常进项票（含未匹配）"
    outstanding = found["outstanding"]
    assert outstanding["value"] == "60" and outstanding["tone"] == "warning"
    assert outstanding["hint"] == "涉及 1 家供应商，另有 1 个任务金额待核实"
    assert outstanding["series"][-1] == "60"
    assert found["review"]["value"] == "2" and found["review"]["delta"] == "1 张来源变化需重审"
    assert found["review"]["series"][-2:] == ["1", "0"]
    assert (found["notify"]["value"], found["notify"]["delta"]) == ("1", "另有 1 个待存合同")
    assert found["notify"]["role"] == "purchase"


def test_anomaly_counts_only_proposals_and_skip_missing_data():
    from backend.modules.matching.service.workbench_service import anomaly_counts

    def check(key, result, value="x"):
        return {"key": key, "label": key, "result": result, "invoiceValue": value}

    rows = [
        {"status": "proposed", "checks": {"items": [check("unit", "mismatch"), check("price", "mismatch")]}},
        {
            "status": "proposed",
            "checks": {"items": [check("unit", "partial"), check("buyer", "missing", None)]},
        },
        {"status": "proposed", "checks": {"items": [check("price", "missing")]}},
        {"status": "proposed", "checks": None},
        {"status": "confirmed", "checks": {"items": [check("amount", "mismatch")]}},
    ]
    assert anomaly_counts(rows) == [
        {"label": "单位", "count": 2, "percent": "100.0"},
    ]


def test_unbound_supplier_reminder_counts_notify_tasks_without_group(engine, ns, world):
    save(ns, engine, bundle([purchase()], [customs("870")]))
    approve(world, "CD870")
    complete_documents(engine)  # 资料齐全后任务停在“待通知供应商”节点
    result = read(engine)
    assert next(k for k in result.kpis if k.key == "notify").value == "1"
    assert (result.unboundNotify.suppliers, result.unboundNotify.tasks) == (1, 1)
    assert result.unboundNotify.names == ["上海 供应商（有限）公司"]
    # 与供应商档案“未绑定”同一口径：有绑定记录（含停用）即不算未绑定
    with engine.begin() as connection:
        supplier_id = connection.execute(text("SELECT supplier_id FROM task_tasks")).scalar_one()
        connection.execute(
            text(
                "INSERT INTO task_supplier_groups (supplier_id, group_name, chat_id, owner_name, owner_userid,"
                " enabled, updated_by) VALUES (:s, '开票群', 'wr-chat', '群主', 'owner', 0, 'user:admin')"
            ),
            {"s": supplier_id},
        )
    result = read(engine)
    assert (result.unboundNotify.suppliers, result.unboundNotify.tasks, result.unboundNotify.names) == (
        0,
        0,
        [],
    )
    assert read(engine, account="other").unboundNotify.suppliers == 0
