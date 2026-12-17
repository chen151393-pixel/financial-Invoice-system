"""进项发票按匹配状态筛选：判定策略、计数与筛选、分页、与单张摘要一致、HTTP 校验。"""

from decimal import Decimal

import pytest
from backend.app import create_app
from backend.modules.matching.dao.allocation_dao import match_counts_by_invoice
from backend.modules.matching.dto.invoice_list_dto import InvoiceListQuery
from backend.modules.matching.dto.matching_dto import CancelBody, SummaryBody
from backend.modules.matching.policy.invoice_match_policy import match_status
from backend.modules.matching.service.invoice_list_service import InvoiceListService
from backend.tests.invoice_files import invoice
from backend.tests.matching_helpers import confirm_groups
from backend.tests.test_matching import FLUID, INK, import_invoices, invoice_id, proposals
from backend.tests.test_matching import engine as engine
from backend.tests.test_matching import ns as ns
from backend.tests.test_matching import reviewed as reviewed
from backend.tests.test_matching import world as world
from backend.tests.test_task import USER
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text

MATCHED = "26000000000000007701"
OTHER = "26000000000000007702"
VOID = "26000000000000007703"


def test_policy_order_and_labels():
    assert match_status("normal", 2)["status"] == "none"
    proposed = match_status("normal", 2, proposed=1, best_confidence=Decimal(90))
    assert (proposed["status"], proposed["label"], proposed["best_confidence"]) == ("proposed", "待审核", 90)
    assert match_status("normal", 2, confirmed=1)["status"] == "partial"
    assert match_status("normal", 2, confirmed=2)["label"] == "已匹配"
    assert match_status("normal", 0)["status"] == "none"
    assert match_status("void", 2, confirmed=2)["label"] == "不参与比对"
    assert match_status("red_letter", 1)["status"] == "excluded"
    assert match_status("void", 1, needs_review=True)["label"] == "待复核"


def query(**values):
    return InvoiceListQuery(**values)


@pytest.fixture
def listed(engine, world, reviewed):
    import_invoices(
        world,
        [
            invoice(MATCHED, [INK, FLUID], remark="SUB-200"),
            invoice(OTHER, [("无关商品", "个", "1", "5.00", "0.65")], seller="无关贸易有限公司"),
            invoice(VOID, [("作废商品", "个", "1", "8.00", "1.04")], status="作废"),
        ],
    )
    return InvoiceListService(engine)


def numbers(result):
    return [row.number for row in result.list.rows]


def test_counts_filter_and_summaries(engine, world, listed):
    everything = listed.query(query())
    assert everything.counts == {
        "all": 3,
        "confirmed": 0,
        "partial": 0,
        "proposed": 1,
        "needs_review": 0,
        "none": 1,
        "excluded": 1,
    }
    assert everything.list.total == 3 and not everything.notice
    assert [row.label for row in everything.summaries] == [
        {MATCHED: "待审核", OTHER: "未匹配", VOID: "不参与比对"}[number] for number in numbers(everything)
    ]
    waiting = listed.query(query(matchStatus="proposed"))
    assert numbers(waiting) == [MATCHED] and waiting.list.total == 1
    assert waiting.counts == everything.counts  # 张数不随所选匹配状态变化
    assert waiting.list.amounts[0].count == 1  # 票面汇总按筛选后的范围
    assert numbers(listed.query(query(matchStatus="excluded"))) == [VOID]
    # 与其他条件取交集；空结果不报错
    assert listed.query(query(matchStatus="proposed", q=OTHER)).list.total == 0
    assert listed.query(query(matchStatus="confirmed")).list.rows == []
    # 与单张摘要接口结果一致
    single = world["queries"].summaries(SummaryBody(invoiceIds=[str(invoice_id(engine, VOID))])).rows[0]
    assert (single.status, single.label) == ("excluded", "不参与比对")


def test_progress_through_partial_confirmed_and_review(engine, world, listed):
    first, _ = proposals(world, invoice_id(engine, MATCHED))
    confirm_groups(world, invoice_id(engine, MATCHED), USER)
    done = listed.query(query(matchStatus="confirmed"))
    assert numbers(done) == [MATCHED] and done.summaries[0].label == "已匹配"
    # 整单通过后取消其中一条明细：发票变为部分匹配
    world["allocations"].cancel(int(first.id), CancelBody(reason="撤回一条"), USER)
    assert numbers(listed.query(query(matchStatus="partial"))) == [MATCHED]
    import_invoices(world, [invoice(MATCHED, [INK, FLUID], remark="SUB-200 换版")], name="changed.xlsx")
    review = listed.query(query(matchStatus="needs_review"))
    assert numbers(review) == [MATCHED] and review.counts["needs_review"] == 1


def test_sql_deduplicates_confirmed_lines_and_omits_inactive_history(engine, world, listed):
    match_id = invoice_id(engine, MATCHED)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE matching_allocations SET status='confirmed', verification_status='valid' "
                "WHERE invoice_id=:id"
            ),
            {"id": match_id},
        )
        row = connection.execute(
            text(
                "SELECT invoice_item_id, purchase_line_id FROM matching_allocations WHERE invoice_id=:id LIMIT 1"
            ),
            {"id": match_id},
        ).one()
        sql = text(
            "INSERT INTO matching_allocations (invoice_id, invoice_item_id, purchase_line_id, quantity, "
            "amount, status, confidence, verification_status, proposed_by, proposed_at, request_id) "
            "VALUES (:id, :item, :purchase, 1, 1, :status, :confidence, :verification, 'test', "
            "CURRENT_TIMESTAMP, :request)"
        )
        for i, (status, confidence, verification) in enumerate(
            [
                ("confirmed", None, "valid"),
                ("confirmed", None, "invalid"),
                ("proposed", 80, "valid"),
                ("proposed", None, "valid"),
                ("cancelled", 99, "invalid"),
                ("rejected", 100, "invalid"),
            ],
            start=1,
        ):
            connection.execute(
                sql,
                dict(
                    id=match_id,
                    item=row[0],
                    purchase=row[1] + 100 + i,
                    status=status,
                    confidence=confidence,
                    verification=verification,
                    request=f"00000000-0000-0000-0000-{i:012d}",
                ),
            )
        aggregates = match_counts_by_invoice(connection, [match_id, invoice_id(engine, VOID)])
        assert aggregates == {match_id: dict(proposed=2, confirmed=2, needs_review=True, best_confidence=80)}
    result = listed.query(query(matchStatus="needs_review"))
    assert numbers(result) == [MATCHED] and result.summaries[0].confirmed == 2


def test_pagination_inside_selected_status(engine, world, listed):
    page = listed.query(query(matchStatus="all", page_size=2, page=2))
    assert page.list.total == 3 and len(page.list.rows) == 1 and page.list.hasPrevious
    assert len(page.summaries) == 1


def test_validation_and_http(context, engine, world, listed):
    with pytest.raises(ValidationError):
        query(matchStatus="unknown")
    with pytest.raises(ValidationError):
        query(date_from="2026-10-10", date_to="2026-10-01")
    app = create_app(context.settings, context.ns, engine)
    with TestClient(app) as client:
        assert client.post("/api/matching/invoices/query", json={}).status_code == 401
        headers = {"Origin": context.settings.origin}
        client.post(
            "/api/session",
            headers=headers,
            json={"username": "admin", "password": context.settings.admin_password},
        )
        response = client.post("/api/matching/invoices/query", json={"matchStatus": "none"}, headers=headers)
        assert response.status_code == 200
        body = response.json()
        assert body["counts"]["all"] == 3 and [row["number"] for row in body["list"]["rows"]] == [OTHER]
        bad = client.post("/api/matching/invoices/query", json={"matchStatus": "x"}, headers=headers)
        assert bad.status_code == 400  # 项目统一把参数校验失败返回为 400
