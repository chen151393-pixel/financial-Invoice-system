"""海关回执列表按业务归属（外贸 / 电商）过滤。"""

from functools import partial

from backend.modules.review.dto.customs_receipt_dto import CustomsReceiptQuery
from backend.modules.review.service.customs_receipt_service import CustomsReceiptService
from backend.modules.source.public import customs_origins_by_number, logistics_declarations_by_ids
from backend.tests.review.test_logistics_customs_match import SCOPE, insert_source
from backend.tests.test_customs_receipts import _import, row
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import bundle, customs, purchase, save
from backend.tests.test_source_storage import ns as ns


def test_business_line_filters_receipts(schema_engine, ns):
    engine = schema_engine
    save(ns, engine, bundle([purchase()], [customs("870")]))
    with engine.begin() as connection:
        insert_source(connection, 31)
    service = CustomsReceiptService(
        engine,
        origin_reader=partial(customs_origins_by_number, logistics_scope=SCOPE),
        logistics_reader=partial(logistics_declarations_by_ids, logistics_scope=SCOPE),
    )
    _import(service, [row("REAL870", "01", "墨水", "个", 10, total=15)])
    _import(service, [row("223120260005227144", "01", "哑铃", "套", 300, total=2832.90)])
    trade = service.browse(CustomsReceiptQuery(businessLine="trade"))
    assert [item.declarationNo for item in trade.items] == ["REAL870"]
    assert trade.counts.receipts == 1
    ecommerce = service.browse(CustomsReceiptQuery(businessLine="ecommerce"))
    assert [item.declarationNo for item in ecommerce.items] == ["223120260005227144"]
    assert ecommerce.counts.receipts == 1
    all_items = service.browse(CustomsReceiptQuery(businessLine="all"))
    assert all_items.counts.receipts == 2
