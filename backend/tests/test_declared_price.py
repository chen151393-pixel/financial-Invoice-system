"""申报幅度与含税比对：财务核对保留申报幅度；发票比对按含税合计，不依赖申报价与汇率。

SQLite 隔离库，合成 NS 数据：报关行 15 USD，销售单汇率 7.1，申报价 106.5 元；子采购含税 100.5 / 20 元。
"""

from decimal import Decimal
from types import SimpleNamespace

import pytest
from backend.core.errors import ApiError
from backend.modules.matching.dto.matching_dto import BatchBody, QueueQuery
from backend.modules.review.mapper.declaration_mapper import declaration
from backend.modules.review.policy.margin_policy import declared_margin
from backend.modules.source.policy.declared_price_policy import (
    declared_cny,
    declared_unit_price,
    pick_sales_order,
)
from backend.modules.source.service.sales_order_reader import WARNING, read_sales_orders
from backend.tests.invoice_files import invoice
from backend.tests.matching_helpers import confirm_groups
from backend.tests.test_matching import FLUID, INK, import_invoices, invoice_id
from backend.tests.test_matching import reviewed as reviewed  # 共用夹具
from backend.tests.test_matching import world as world  # 共用夹具
from backend.tests.test_review import events as events  # 共用夹具
from backend.tests.test_review import group
from backend.tests.test_review import service as service  # 共用夹具
from backend.tests.test_source_storage import bundle, customs, purchase, rows, save
from backend.tests.test_source_storage import engine as engine  # 共用夹具
from backend.tests.test_source_storage import ns as ns  # 共用夹具
from backend.tests.test_task import USER
from sqlalchemy import text


def set_rate(engine, rate):
    with engine.begin() as connection:
        value = None if rate is None else str(rate)
        connection.execute(text("UPDATE source_sales_orders SET exchange_rate = :r"), {"r": value})


def test_sales_order_choice_and_cny_conversion():
    usd = {"id": 1, "order_no": "SO1", "currency": "USD", "exchange_rate": Decimal("7.1")}
    other = {"id": 2, "order_no": "SO2", "currency": "USD", "exchange_rate": Decimal("7.2")}
    assert pick_sales_order("SO2", [usd, other, usd]) == (other, "")
    assert pick_sales_order("SO9", [usd, usd]) == (None, "未匹配到对应销售单")
    assert pick_sales_order("SO9", [usd, other]) == (None, "未匹配到对应销售单")
    assert declared_cny(Decimal("15"), Decimal("1.5"), "USD", usd)[:2] == (Decimal("106.5"), Decimal("10.65"))
    assert declared_cny(Decimal("15"), None, "CNY", None)[0] == Decimal("15")
    assert declared_cny(Decimal("15"), None, "EUR", usd)[2] == "报关行币种与销售单币种不一致"
    assert declared_cny(Decimal("15"), None, "USD", {**usd, "exchange_rate": None})[2] == "销售单汇率待同步"


@pytest.mark.parametrize("currency", ["USD", "US Dollar", "美元", " us dollar "])
def test_margin_uses_purchase_amount_and_original_order_quantity(currency):
    # 参与取价的采购单位与报关单位一致，关联子采购报关数量合计与报关数量一致。
    customs_row = {
        "quantity": Decimal("10"),
        "unit": "个",
        "unit_price": Decimal("3"),
        "declared_quantity": Decimal("10"),
        "declared_unit": "个",
        "amount": Decimal("15"),
        "declared_unit_price": Decimal("1.5"),
        "currency": currency,
        "sales_order_no": "SO1",
    }
    orders = {1: {"currency": "CNY", "sales_order_id": 9}}
    sales = {9: {"id": 9, "order_no": "SO1", "currency": "USD", "exchange_rate": Decimal("7.1")}}
    line = {
        "id": 1,
        "purchase_order_id": 1,
        "amount": Decimal("113"),
        "tax_rate": Decimal("0.13"),
        "quantity": Decimal("10"),
        "unit": "个",
        "declared_quantity": Decimal("10"),
        "declared_unit": "个",
        "parent_purchase_unit": "个",
    }
    before = dict(customs_row)
    result = declared_margin(customs_row, [line], orders, sales)
    assert (result["status"], result["margin"], result["original"], result["declared"]) == (
        "ok",
        Decimal("6.534"),
        Decimal("10"),
        Decimal("10.65"),
    )
    assert result["note"] == ""
    assert result["gross_margin"] == Decimal("6.133")
    assert customs_row == before
    # 采购金额决定比较价；报关行原采购单价不再参与。
    assert (
        declared_margin(customs_row, [{**line, "amount": Decimal("999999")}], orders, sales)["status"]
        == "negative"
    )
    assert declared_margin({**customs_row, "unit_price": None}, [line], orders, sales) == result
    assert declared_margin({**customs_row, "amount": None, "quantity": None}, [line], orders, sales) == result
    # 仅缺少申报单价时，复用同一报关行的总价 / 报关数量。
    assert declared_margin({**customs_row, "declared_unit_price": None}, [line], orders, sales) == result
    for field, value in (("amount", None), ("declared_quantity", None), ("declared_quantity", Decimal(0))):
        unavailable = declared_margin(
            {**customs_row, "declared_unit_price": None, field: value}, [line], orders, sales
        )
        assert unavailable["status"] == "unavailable"
        assert ("无法试算" if field == "amount" else "数量口径待核对") in unavailable["note"]
    assert declared_margin(customs_row, [line], orders, {})["status"] == "unavailable"


@pytest.mark.parametrize("currency", ["CNY", "人民币", "Chinese Yuan"])
def test_cny_names_do_not_require_exchange_rate(currency):
    assert declared_cny(Decimal("15"), Decimal("1.5"), currency, None) == (Decimal("15"), Decimal("1.5"), "")


@pytest.mark.parametrize("currency", [None, "", "1", "$", "元", "UNKNOWN"])
def test_unknown_currency_does_not_use_available_rate(currency):
    sales = {"currency": currency, "exchange_rate": Decimal("6.71")}
    assert declared_cny(Decimal("2127.27"), None, currency, sales) == (None, None, "报关行币种待核实")
    assert declared_cny(Decimal("2127.27"), None, "USD", sales) == (None, None, "销售单币种待核实")


def test_customs_currency_name_uses_synced_sales_rate():
    sales = {"currency": "USD", "exchange_rate": Decimal("6.71")}
    assert declared_cny(Decimal("2127.27"), Decimal("35.45"), "US Dollar", sales) == (
        Decimal("14273.9817"),
        Decimal("237.8695"),
        "",
    )
    assert declared_cny(Decimal("2127.27"), None, "Euro", sales)[2] == ("报关行币种与销售单币种不一致")


def test_margin_does_not_display_negative_zero():
    result = declared_margin(
        {
            "declared_unit": "片",
            "declared_quantity": Decimal("1"),
            "amount": Decimal("2127.27"),
            "declared_unit_price": Decimal("35.45"),
            "unit_price": Decimal("40.058613"),
            "currency": "US Dollar",
            "sales_order_no": "SO1",
        },
        [
            {
                "declared_unit": "片",
                "amount": Decimal("237.87"),
                "quantity": Decimal("1"),
                "tax_rate": Decimal("0"),
                "unit": "片",
                "parent_purchase_unit": "片",
                "declared_quantity": Decimal("1"),
                "purchase_order_id": 1,
            }
        ],
        {1: {"currency": "CNY", "sales_order_id": 9}},
        {9: {"id": 9, "order_no": "SO1", "currency": "USD", "exchange_rate": Decimal("6.71")}},
        tolerance=Decimal("0"),
    )
    assert str(result["margin"]) == "0.000"
    assert result["status"] == "negative"  # 关闭容差时，即使幅度舍入为零仍提示倒挂
    assert result["note"] == "报关单价低于不含税采购单价"


def test_review_page_shows_margin_per_customs_line(ns, engine, service):
    order = purchase(amounts=("120.00", "20.00"))
    for _, record in order[2]:
        record["custrecord_swc_subpo_item_bgunit"] = "个"
        record["custrecord_swc_subpo_item_bgqty"] = Decimal("10")
    order[2][0][1]["custrecord_swc_subpo_item_ratewithrate"] = Decimal("12")
    order[2][1][1]["custrecord_swc_subpo_item_ratewithrate"] = Decimal("2")
    save(ns, engine, bundle([order], [customs("870")]))
    lines = group(service, "CD870").customsLines
    assert [(line.margin, line.marginStatus) for line in lines] == [
        ("0.267%", "ok"),
        ("502.410%", "ok"),
    ]
    assert [line.grossMargin for line in lines] == ["0.267%", "83.400%"]
    assert lines[0].declaredUnitPriceCny == "10.65" and lines[0].originalUnitPriceCny == "10.619"
    assert lines[0].marginNote == ""
    assert lines[0].purchaseLines[0].salesOrderExchangeRate == "7.1"
    set_rate(engine, None)
    lines = group(service, "CD870").customsLines
    assert lines[0].margin == "" and lines[0].marginStatus == "unavailable" and "汇率" in lines[0].marginNote
    assert lines[0].purchaseLines[0].salesOrderExchangeRate == ""
    # 汇率不参与内容摘要：汇率变化不会让报关单需要重审
    assert rows(engine, "SELECT content_sha256 FROM source_customs_declarations")[0]["content_sha256"] == (
        group(service, "CD870").contentSha256
    )


def test_review_page_estimates_missing_declared_price(ns, engine, service):
    # NS 未填申报单价：按报关金额 15 ÷ 报关数量 10 试算 1.5，申报幅度与填写时相同并标注试算
    order = purchase(amounts=("120.00", "20.00"))
    for _, record in order[2]:
        record["custrecord_swc_subpo_item_bgunit"] = "个"
        record["custrecord_swc_subpo_item_bgqty"] = Decimal("10")
    customs_id, head, lines = customs("870")
    for _, record in lines:
        del record["custrecord_swc_grossamountzj"]
    save(ns, engine, bundle([order], [(customs_id, head, lines)]))
    shown = group(service, "CD870").customsLines
    assert [(line.price, line.priceEstimated) for line in shown] == [("1.5", True), ("1.5", True)]
    assert shown[0].declaredUnitPriceCny == "10.65" and shown[0].margin == "0.267%"


def test_estimated_declared_unit_price_preserves_precision():
    assert declared_unit_price(
        {"declared_unit_price": None, "amount": Decimal("2423.14"), "declared_quantity": Decimal("11760")}
    ) == (Decimal("0.20604932"), True)


def test_purchase_sales_rate_preserves_precision_and_requires_own_relation(ns, engine, service):
    save(ns, engine, bundle([purchase()], [customs("870")]))
    content = service.declarations.detail(int(group(service, "CD870").id))
    sales_id = content["orders"][0]["sales_order_id"]
    content["sales_orders"][sales_id]["exchange_rate"] = Decimal("6.712345678901")

    def displayed():
        result = declaration(content, "pending", False, None, True, "")
        return result.customsLines[0].purchaseLines[0].salesOrderExchangeRate

    assert displayed() == "6.712345678901"
    # 即使本张报关单已有其他销售订单汇率，也不能借给缺少关联的子采购单。
    content["orders"][0]["sales_order_id"] = None
    assert displayed() == ""
    content["orders"][0]["sales_order_id"] = sales_id
    content["sales_orders"] = {}
    assert displayed() == ""


def total_amount(world, engine, number):
    """整单建议按发票行与采购明细的含税合计比对。"""
    (found,) = world["queries"].invoice(invoice_id(engine, number)).groups
    return found, next(check for check in found.items[0].checks if check.key == "amount")


def test_invoice_gross_difference_needs_note_and_blocks_batch(engine, world, reviewed):
    # 不含税金额不变，仅增加税额：合计金额必须识别这 1 元差异。
    higher = (*INK[:4], "12.56")
    import_invoices(world, [invoice("26000000000000005501", [higher, FLUID], remark="SUB-200")])
    target = invoice_id(engine, "26000000000000005501")
    found, check = total_amount(world, engine, "26000000000000005501")
    assert check.label == "合计金额" and check.result == "mismatch"
    assert check.invoiceValue == "101.5" and check.purchaseValue == "100.5"
    assert check.difference == "1"
    assert "合计金额不一致" in found.noteReasons
    batch = world["allocations"].confirm_batch(BatchBody(ids=found.allocationIds), USER)
    assert batch["confirmed"] == 0 and len(batch["skipped"]) == 2
    with pytest.raises(ApiError) as error:
        confirm_groups(world, target, USER)
    assert error.value.status == 400 and "合计金额不一致" in error.value.message
    confirm_groups(world, target, USER, note="已核实含税差额")
    assert {row["status"] for row in rows(engine, "SELECT status FROM matching_allocations")} == {"confirmed"}


@pytest.mark.parametrize("rate", [None, Decimal("5")])
def test_matching_total_does_not_depend_on_declared_price(engine, world, reviewed, rate):
    set_rate(engine, rate)
    import_invoices(world, [invoice("26000000000000005502", [INK, FLUID], remark="SUB-200")])
    found, check = total_amount(world, engine, "26000000000000005502")
    assert check.result == "match"
    assert check.invoiceValue == check.purchaseValue == "100.5"
    assert all(check.key != "price" for item in found.items for check in item.checks)
    assert not found.noteReasons
    confirm_groups(world, invoice_id(engine, "26000000000000005502"), USER)


def test_queue_only_abnormal_or_normal(engine, world, reviewed):
    import_invoices(world, [invoice("26000000000000005503", [INK, FLUID], remark="SUB-200")])
    queries = world["queries"]
    normal = queries.queue(QueueQuery(anomaly="normal"))
    assert normal.total == 2 and normal.rows[0].anomalies == [] and normal.counts["all"] == 2
    assert queries.queue(QueueQuery(anomaly="abnormal")).total == 0
    set_rate(engine, Decimal("5"))
    higher = (*INK[:4], "12.56")
    import_invoices(world, [invoice("26000000000000005504", [higher, FLUID], remark="SUB-200")])
    abnormal = queries.queue(QueueQuery(anomaly="abnormal"))
    assert abnormal.total == 1 and "金额" in abnormal.rows[0].anomalies
    assert queries.queue(QueueQuery(anomaly="normal")).total == 3


def test_sales_rate_read_failure_does_not_block_saving():
    def fail(kind, ids):
        raise ApiError(502, "NS 不可用")

    data = {"purchases": purchase()[0:0] or [purchase()], "warnings": []}
    assert read_sales_orders(SimpleNamespace(relation_rows=fail), data) is None
    assert data["warnings"] == [WARNING]
    reads = []
    found = read_sales_orders(
        SimpleNamespace(
            relation_rows=lambda kind, ids: reads.append((kind, ids)) or [{"id": "90", "tranid": "SO1"}]
        ),
        {"purchases": [purchase()], "warnings": []},
    )
    assert reads == [("sales_headers", ["90"])] and found == {"90": {"id": "90", "tranid": "SO1"}}
