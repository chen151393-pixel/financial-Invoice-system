"""关联采购下单口径取价；子采购展示、合并与冻结继续保留原口径。"""

from copy import deepcopy
from decimal import Decimal

import pytest
from backend.modules.review.dto.review_dto import DeclarationListQuery
from backend.modules.review.mapper.declaration_mapper import purchase_line, review_lines
from backend.modules.review.policy.auto_review_policy import auto_review_reasons, margin_alert
from backend.modules.review.policy.margin_policy import declared_margin
from backend.modules.review.policy.purchase_display_policy import group_purchase_lines
from backend.tests.test_review import events as events
from backend.tests.test_review import group
from backend.tests.test_review import service as service
from backend.tests.test_source_storage import bundle, customs, save
from backend.tests.test_source_storage import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_source_storage import purchase as source_purchase


def purchase(quantity="100", declared="1525", amount="8113", price="81.13"):
    return {
        "id": 1,
        "purchase_order_id": 1,
        "source_line_key": "line-1",
        "quantity": Decimal(quantity),
        "unit": "卷",
        "parent_purchase_unit": "卷",
        "declared_quantity": Decimal(declared),
        "declared_unit": "平方米",
        "unit_price": Decimal(price),
        "amount": Decimal(amount),
        "amount_status": "matched",
        "tax_rate": Decimal("0.13"),
        "declaration_name": "膜",
        "item_name": "膜",
        "specification": "0.305×50m",
    }


ORDER = {
    "id": 1,
    "ns_internal_id": "200",
    "supplier_id": 1,
    "company_id": 1,
    "parent_order_no": "PO-1",
    "order_no": "SUB-1",
    "supplier_name": "供应商",
    "currency": "CNY",
    "sales_order_id": 9,
}
SALES = {9: {"id": 9, "order_no": "SO1", "currency": "USD", "exchange_rate": Decimal("7.1")}}
# 比价使用采购下单单位；报关行的原始单位和数量保留供追溯。
CUSTOMS = {
    "quantity": Decimal("1525"),
    "unit": "平方米",
    "unit_price": Decimal("5.32"),
    "declared_quantity": Decimal("1525"),
    "declared_unit": "平方米",
    "declared_unit_price": Decimal("5.414162"),
    "currency": "CNY",
    "sales_order_no": "SO1",
}


@pytest.mark.parametrize(
    "row,expected",
    [(purchase(), "5.320"), (purchase("80", "1220", "18452.6", "230.6575"), "15.125")],
)
def test_screenshot_values_share_declared_quantity_unit_and_tax_inclusive_price(row, expected):
    before = deepcopy(row)
    shown = purchase_line(ORDER, row)
    result = declared_margin(
        {**CUSTOMS, "quantity": row["declared_quantity"], "declared_quantity": row["declared_quantity"]},
        [row],
        {1: ORDER},
        SALES,
    )
    assert (shown.quantity, shown.unit, shown.price, shown.scope) == (
        str(row["declared_quantity"]),
        "平方米",
        expected,
        "declared",
    )
    assert result["purchase"]["cny"] == (
        Decimal("71.7965") if row["quantity"] == 100 else Decimal("204.121625")
    )
    assert "原采购数量" in shown.note and str(row["unit_price"]) in shown.note
    (frozen,) = review_lines({"orders": [ORDER], "purchase_lines": [row], "links": []})
    assert (frozen["quantity"], frozen["unit"], frozen["amount"]) == (row["quantity"], "卷", row["amount"])
    assert row == before


def test_purchase_display_grouping_preserves_original_rows_for_weighted_price():
    rows = [
        {**purchase("20", "305", amount, price), "id": index}
        for index, (amount, price) in enumerate(
            [("4000", "200"), ("4500", "225"), ("5000", "250"), ("4952.6", "247.63")], 1
        )
    ]
    (shown,) = group_purchase_lines([purchase_line(ORDER, row).model_dump() for row in rows])
    assert (shown["quantity"], shown["unit"], shown["price"], shown["amount"]) == (
        "1220",
        "平方米",
        "15.125",
        "18452.6",
    )
    assert len(shown["members"]) == 4
    result = declared_margin(
        {
            **CUSTOMS,
            "declared_unit_price": Decimal("15.392742"),
            "quantity": Decimal("1220"),
            "declared_quantity": Decimal("1220"),
        },
        rows,
        {1: ORDER},
        SALES,
    )
    assert result["purchase"]["cny"] > Decimal("200")
    assert result["status"] == "unit_mismatch"
    assert result["purchase"]["quantity"] == Decimal("80")


@pytest.mark.parametrize(
    "field,value",
    [
        ("declared_quantity", None),
        ("declared_quantity", Decimal(0)),
        ("declared_quantity", Decimal(-1)),
        ("declared_unit", None),
        ("amount", None),
    ],
)
def test_missing_purchase_basis_blocks_margin(field, value):
    row = {**purchase(), field: value}
    shown = purchase_line(ORDER, row)
    assert shown.price == ("5.320" if field == "declared_unit" else "")
    if field == "declared_quantity" and value is None:
        assert shown.quantity == ""
    result = declared_margin(CUSTOMS, [row], {1: ORDER}, SALES)
    assert result["status"] == "unavailable" and result["margin"] is None
    assert "缺失" in result["note"] or "须大于 0" in result["note"]


def test_purchase_declared_unit_mismatch_blocks_comparison_before_summing():
    row = {**purchase(), "unit": "平方米", "declared_unit": "千克"}
    result = declared_margin(CUSTOMS, [row], {1: ORDER}, SALES)
    assert result["status"] == "unavailable" and result["margin"] is None
    assert "报关单位不一致" in result["note"]


def test_saved_source_and_materialized_page_preserve_both_quantity_bases(ns, engine, service):
    order, declaration = source_purchase(), customs()
    for _, row in order[2]:
        row.update(
            custrecord_swc_subpo_item_qty=Decimal("100"),
            custrecord_swc_subpo_item_unit="卷",
            custrecord_swc_subpo_item_bgqty=Decimal("1525"),
            custrecord_swc_subpo_item_bgunit="平方米",
            custrecord_swc_subpo_item_ratewithrate=Decimal("81.13"),
            custrecord_swc_subpo_item_amountwithtax=Decimal("8113"),
        )
    for _, row in declaration[2]:
        row.update(
            # 保留报关原始字段；本用例的实际采购单位“卷”与报关单位不同。
            custrecord_swc_quantity=Decimal("1525"),
            custrecord_swc_unit="平方米",
            custrecord_swc_delare_quantity=Decimal("1525"),
            custrecord_swc_delare_unit="平方米",
            custrecord_swc_grossamountzj=Decimal("0.8"),
        )
    data = bundle([order], [declaration])
    for parent in data["relation_evidence"]["870"]["parentLines"]:
        parent["unitname"] = "卷"
    save(ns, engine, data)
    result = group(service, "CD870")
    assert not result.unlinkedLines
    for line in result.customsLines:
        (child,) = line.purchaseLines
        assert (child.quantity, child.unit, child.price, child.purchaseQuantity, child.purchaseUnit) == (
            "1525",
            "平方米",
            "5.320",
            "100",
            "卷",
        )
        assert line.originalUnitPriceCny == ""
        assert line.declaredUnitPriceCny == ""
        assert line.originalPriceUnit == "卷" and line.declaredPriceUnit == "平方米"
        assert line.marginStatus == "unit_mismatch" and line.purchaseUnitPriceUsd == "10.112"


def test_display_price_uses_amount_and_declared_quantity_even_without_source_price():
    row = purchase(amount="8113.01")
    assert purchase_line(ORDER, row).price == "5.320"
    row["unit_price"] = None
    assert purchase_line(ORDER, row).price == "5.320"


@pytest.mark.parametrize(
    "amount,quantity,expected",
    [
        ("242310.6", "17687.33", "13.700"),
        ("13.699", "1", "13.699"),
        ("13.695", "1", "13.695"),
        ("13.694", "1", "13.694"),
        ("13.6945", "1", "13.695"),
        ("9.9995", "1", "10.000"),
        ("14", "1", "14.000"),
        ("0", "1", "0.000"),
    ],
)
def test_display_price_rounds_half_up_and_preserves_three_decimal_places(amount, quantity, expected):
    row = purchase(declared=quantity, amount=amount, price="23.45")
    assert purchase_line(ORDER, row).price == expected


@pytest.mark.parametrize(
    "quantity", [None, Decimal(0), Decimal(-1), Decimal("1524"), Decimal("1525.00000001")]
)
def test_existing_prices_require_valid_matching_declared_quantity(quantity):
    row = purchase(amount="999999")
    # 原始数量留空，数量校验仍使用报关数量及子采购报关数量合计。
    result = declared_margin(
        {**CUSTOMS, "quantity": None, "declared_quantity": quantity}, [row], {1: ORDER}, {}
    )
    expected = "unavailable" if quantity is None or quantity <= 0 else "quantity_mismatch"
    assert result["status"] == expected and result["margin"] is None
    assert "数量" in result["note"]
    assert not margin_alert([result])


@pytest.mark.parametrize("price", [None, Decimal(0), Decimal(-1)])
def test_invalid_customs_original_price_does_not_block_purchase_price(price):
    result = declared_margin(
        {**CUSTOMS, "unit_price": price, "amount": Decimal("8113")}, [purchase()], {1: ORDER}, SALES
    )
    assert result["status"] == "unit_mismatch"
    assert result["purchase"]["cny"] == Decimal("71.7965")


@pytest.mark.parametrize("price", [Decimal(0), Decimal(-1)])
def test_invalid_present_declared_price_does_not_trigger_estimate(price):
    result = declared_margin(
        {**CUSTOMS, "declared_unit_price": price, "amount": Decimal("8113")},
        [{**purchase(), "unit": "平方米", "parent_purchase_unit": "平方米"}],
        {1: ORDER},
        SALES,
    )
    assert result["status"] == "unavailable" and "须大于 0" in result["note"]


def test_cd000849_uses_linked_purchase_amounts_instead_of_customs_original_price():
    first = purchase("1625", "1625", "29575", "18.2")
    second = {**purchase("5375", "5375", "83425", "15.52"), "purchase_order_id": 2, "id": 2}
    first["unit"] = second["unit"] = first["declared_unit"] = second["declared_unit"] = "个"
    first["parent_purchase_unit"] = second["parent_purchase_unit"] = "个"
    customs_row = {
        **CUSTOMS,
        "unit": "个",
        "declared_unit": "个",
        "quantity": Decimal("7000"),
        "declared_quantity": Decimal("7000"),
        "amount": Decimal("14840"),
        "unit_price": Decimal("2.12"),
        "declared_unit_price": Decimal("2.12"),
        "currency": "USD",
    }
    orders = {1: {**ORDER, "sales_order_id": 9}, 2: {**ORDER, "id": 2, "sales_order_id": 9}}
    sales = {9: {"id": 9, "order_no": "SO1", "currency": "USD", "exchange_rate": Decimal("6.78")}}
    result = declared_margin(customs_row, [first, second], orders, sales)
    assert result["status"] == "ok"
    assert result["purchase"]["quantity"] == Decimal("7000")
    assert result["original"] > Decimal("14")
    assert result["declared"] == Decimal("14.3736")
    assert (
        declared_margin({**customs_row, "declared_unit_price": None}, [first, second], orders, sales)
        == result
    )


def test_missing_child_amount_blocks_auto_review_and_margin():
    row = {**purchase(), "amount": None}
    result = declared_margin(CUSTOMS, [row], {1: ORDER}, SALES)
    assert result["status"] == "unavailable"
    assert "子采购含税金额缺失" in auto_review_reasons("pending", False, 0, [row], True, [result])


def test_materialized_page_shows_quantity_mismatch_without_price_alert(ns, engine, service):
    order, declaration = source_purchase(amounts=("99999", "99999")), customs()
    for _, row in order[2]:
        row["custrecord_swc_subpo_item_bgunit"] = "个"
        row["custrecord_swc_subpo_item_bgqty"] = Decimal("9")
    save(ns, engine, bundle([order], [declaration]))
    result = group(service, "CD870")
    assert result.quantityMismatch and not result.unitMismatch
    assert not result.marginAlert and not result.autoReview.eligible
    for line in result.customsLines:
        assert line.marginStatus == "quantity_mismatch" and line.margin == ""
        assert line.marginNote == "数量不一致（报关行 10，子采购报关合计 9）"
        assert line.originalUnitPriceCny == line.declaredUnitPriceCny == ""
    page = service.browse(DeclarationListQuery(status="margin_alert"))
    assert page.total == page.counts["marginAlert"] == 0


def test_cd000954_child_total_mismatch_sets_quantity_label_and_blocks_auto_review():
    customs_row = {
        **CUSTOMS,
        "unit": "卷",
        "declared_unit": "卷",
        "quantity": Decimal("1259"),
        "declared_quantity": Decimal("1259"),
    }
    children = [{**purchase(declared="245"), "declared_unit": "卷"}]
    result = declared_margin(customs_row, children, {1: ORDER}, SALES)
    assert result["status"] == "quantity_mismatch"
    assert result["note"] == "数量不一致（报关行 1259，子采购报关合计 245）"
    assert result["margin"] is result["original"] is result["declared"] is None
    assert not margin_alert([result])
    assert auto_review_reasons("pending", False, 0, children, True, [result]) == [
        "报关或关联子采购口径不一致：数量不一致（报关行 1259，子采购报关合计 245）"
    ]


def test_cd000835_checks_linked_declared_quantity_even_when_original_unit_differs():
    # 原始单位为包，报关为千克，仍核对实际关联的子采购报关数量。
    customs_row = {
        **CUSTOMS,
        "unit": "包",
        "declared_unit": "千克",
        "declared_quantity": Decimal("24965.5"),
        "unit_price": Decimal("13.584993"),
        "declared_unit_price": Decimal("8.2038"),
    }
    children = [
        {**purchase(declared="20000"), "declared_unit": "千克"},
        {**purchase(declared="21260"), "declared_unit": "千克"},
    ]
    result = declared_margin(customs_row, children, {1: ORDER}, SALES)
    assert result["note"] == "数量不一致（报关行 24965.5，子采购报关合计 41260）"
    assert result["status"] == "quantity_mismatch" and result["margin"] is None
    assert not margin_alert([result])
    # 改变原始单位及数量，实际关联的报关数量校验结果相同。
    same = {**customs_row, "unit": "千克", "quantity": Decimal("24965.5")}
    result = declared_margin(same, children, {1: ORDER}, SALES)
    assert result["note"] == "数量不一致（报关行 24965.5，子采购报关合计 41260）"
    assert result["status"] == "quantity_mismatch" and not margin_alert([result])


def test_quantity_check_resolves_unit_ids_and_preserves_raw_purchase_quantity():
    row = {**purchase(), "quantity": Decimal("999999"), "declared_unit": "25"}
    result = declared_margin(CUSTOMS, [row], {1: ORDER}, SALES, unit_names={"25": "平方米"})
    assert result["status"] == "unit_mismatch"
    assert result["purchase"]["quantity"] == Decimal("999999")


def test_no_linked_rows_requires_quantity_review():
    result = declared_margin(CUSTOMS, [], {}, {})
    assert result["status"] == "unavailable" and "没有行级关联" in result["note"]
