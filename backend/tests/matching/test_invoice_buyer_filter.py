"""比对页购买方抬头：展示、筛选、四卡计数，以及旧 API 票按账套补充抬头。"""

import pytest
from backend.modules.invoice.dto.invoice_dto import InvoiceQuery
from backend.modules.invoice.entity import headers
from backend.modules.invoice.service.invoice_service import InvoiceService
from backend.modules.matching.dto.invoice_list_dto import InvoiceListQuery
from backend.modules.matching.dto.matching_dto import QueueQuery
from backend.modules.matching.service.invoice_list_service import InvoiceListService
from backend.tests.invoice_files import invoice
from backend.tests.test_matching import FLUID, INK, import_invoices, invoice_id
from backend.tests.test_matching import engine as engine
from backend.tests.test_matching import ns as ns
from backend.tests.test_matching import reviewed as reviewed
from backend.tests.test_matching import world as world
from backend.tests.test_source_storage import rows
from sqlalchemy import update

PENDING, OLD, OTHER, EXCEL = (f"2600000000000000880{n}" for n in range(1, 5))
A, B = "采购（上海）有限公司", "采购公司乙"


@pytest.fixture
def world_with_buyers(engine, world, reviewed):
    other = [("无关商品", "个", "1", "5.00", "0.65")]
    import_invoices(
        world,
        [
            invoice(PENDING, [INK, FLUID], remark="SUB-200"),
            *(invoice(number, other, seller="无关贸易有限公司") for number in (OLD, OTHER, EXCEL)),
        ],
    )
    # OLD 是购买方上线前入库的票：与 PENDING 同账套但票头没有购买方。
    for number, account, buyer, normalized in (
        (PENDING, "open2:one", A, "采购(上海)有限公司"),
        (OLD, "open2:one", None, None),
        (OTHER, "professional:two", B, "采购公司乙"),
    ):
        with engine.begin() as connection:
            connection.execute(
                update(headers)
                .where(headers.c.invoice_no == number)
                .values(lemon_account=account, buyer_name=buyer, buyer_name_normalized=normalized)
            )
    return world


def titles(result):
    return {row.number: row.buyerTitle for row in result.list.rows}


def test_queue_shows_and_filters_buyer(world_with_buyers):
    queue = world_with_buyers["queries"].invoice_queue
    everything = queue(QueueQuery())
    assert everything.buyers == sorted([A, B])
    assert [(row.invoice.number, row.buyerTitle) for row in everything.rows] == [(PENDING, A)]
    # 半角括号与空格写法视为同一抬头
    assert queue(QueueQuery(buyer=" 采购(上海)有限公司 ")).counts["pending"] == 1
    empty = queue(QueueQuery(buyer=B))
    assert empty.total == empty.counts["pending"] == 0
    assert empty.buyers == everything.buyers
    assert queue(QueueQuery(buyer=A, invoiceNo="8802")).total == 0
    assert queue(QueueQuery(buyer="采购")).total == 0


def test_status_list_and_old_invoice_use_account_title(engine, world_with_buyers):
    before = rows(engine, "SELECT id, buyer_name FROM invoice_headers ORDER BY id")
    service = InvoiceListService(engine)
    assert titles(service.query(InvoiceListQuery())) == {PENDING: A, OLD: A, OTHER: B, EXCEL: None}
    owned = service.query(InvoiceListQuery(buyer=A, matchStatus="none"))
    assert titles(owned) == {OLD: A}
    assert (owned.counts["all"], owned.counts["proposed"], owned.counts["none"]) == (2, 1, 1)
    assert titles(service.query(InvoiceListQuery(buyer=B))) == {OTHER: B}
    invoices = InvoiceService(engine)
    assert invoices.browse(InvoiceQuery(buyer=A)).total == 2
    detail = invoices.detail(invoice_id(engine, OLD))
    assert (detail.buyer, detail.buyerTitle) == (None, A)
    assert rows(engine, "SELECT id, buyer_name FROM invoice_headers ORDER BY id") == before
