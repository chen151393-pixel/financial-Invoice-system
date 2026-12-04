"""申报幅度与毛利率的不同分母、除零保护和无效口径。"""

from decimal import Decimal as D

import pytest
from backend.modules.review.mapper.declaration_mapper import margin_fields
from backend.modules.review.policy.auto_review_policy import auto_review_reasons
from backend.modules.review.policy.margin_policy import declared_margin
from backend.tests.test_review_purchase_price import CUSTOMS, ORDERS, SALES, row


@pytest.mark.parametrize(
    "declared,cost,margin,gross",
    [
        ("120", "100", "20.000", "16.667"),
        ("100", "120", "-16.667", "-20.000"),
        ("300", "100", "200.000", "66.667"),
        ("100", "100", "0.000", "0.000"),
        ("99.9999", "100", "0.000", "0.000"),
    ],
)
def test_two_ratios_use_their_own_denominators_and_display_precision(declared, cost, margin, gross):
    customs = {**CUSTOMS, "currency": "CNY", "declared_quantity": D(1), "declared_unit_price": D(declared)}
    # 大数量让分级金额保留微小单价差；采购数量不取报关数量。
    purchase = {**row(quantity="1000000", gross=str(D(cost) * 1000000), tax="0"), "declared_quantity": D(1)}
    result = declared_margin(customs, [purchase], ORDERS, {9: {**SALES[9], "exchange_rate": D(1)}})
    assert result["margin"] == D(margin)
    assert result["gross_margin"] == D(gross)
    fields = margin_fields(result)
    assert fields["margin"] == f"{margin}%"
    assert fields["grossMargin"] == f"{gross}%"


def test_zero_cost_keeps_gross_margin_and_prices_but_blocks_auto_review():
    customs = {**CUSTOMS, "declared_quantity": D(1)}
    purchases = [row(quantity="1", gross="0", tax="0")]
    result = declared_margin(customs, purchases, ORDERS, SALES)
    assert result["margin"] is None and result["gross_margin"] == D("100.00")
    assert result["original"] == 0 and result["declared"] > 0
    assert margin_fields(result)["grossMargin"] == "100.000%"
    assert margin_fields(result)["margin"] == ""
    reasons = auto_review_reasons("pending", False, 0, purchases, True, [result])
    assert len(reasons) == 1 and "三位小数显示为 0" in reasons[0]


@pytest.mark.parametrize(
    "declared,cost,margin,gross",
    [
        ("0.14", "0.125292101", "12.000%", "10.714%"),
        ("0.14049", "0.1254996", "12.000%", "10.714%"),
        ("251.67", "222.717321", "13.000%", "11.504%"),
    ],
)
@pytest.mark.parametrize("rate", ["1", "6.71"])
def test_ratios_match_visible_usd_prices_without_double_rounding(declared, cost, margin, gross, rate):
    customs = {**CUSTOMS, "declared_quantity": D(1), "declared_unit_price": D(declared)}
    purchases = [
        {**row(quantity="1000000000", gross=str(D(cost) * 1000000000), tax="0"), "declared_quantity": D(1)}
    ]
    sales = {9: {**SALES[9], "exchange_rate": D(rate)}}
    orders = {key: {**order, "currency": "USD"} for key, order in ORDERS.items()}
    result = declared_margin(customs, purchases, orders, sales)
    fields = margin_fields(result)
    assert fields["margin"] == margin and fields["grossMargin"] == gross
    if D(cost) < 1:
        assert fields["purchaseUnitPriceUsd"] == "0.125"


def test_cny_declaration_rounds_visible_usd_purchase_before_converting():
    customs = {**CUSTOMS, "currency": "CNY", "declared_quantity": D(1), "declared_unit_price": D("0.9394")}
    purchases = [{**row(quantity="1000", gross="950"), "declared_quantity": D(1)}]
    sales = {9: {**SALES[9], "exchange_rate": D("6.71")}}
    result = declared_margin(customs, purchases, ORDERS, sales)
    # 页面申报人民币 0.939；采购美元 0.125，换为人民币 0.83875。
    assert result["margin"] == D("11.952")
    assert result["gross_margin"] == D("10.676")


def test_positive_purchase_rounds_to_zero_but_keeps_gross_margin():
    customs = {**CUSTOMS, "declared_quantity": D(1), "declared_unit_price": D("0.14")}
    result = declared_margin(
        customs, [{**row(quantity="100000", gross="1", tax="0"), "declared_quantity": D(1)}], ORDERS, SALES
    )
    assert result["margin"] is None and result["gross_margin"] == D("100.000")
    assert margin_fields(result)["purchaseUnitPriceUsd"] == "0"
    assert "三位小数显示为 0" in result["note"]


def test_positive_declaration_rounds_to_zero_and_blocks_both_ratios():
    result = declared_margin(
        {**CUSTOMS, "declared_quantity": D(1), "declared_unit_price": D("0.00049")},
        [row(quantity="1", gross="0", tax="0")],
        ORDERS,
        SALES,
    )
    assert result["margin"] is result["gross_margin"] is None
    assert "三位小数显示为 0" in result["note"]


@pytest.mark.parametrize(
    "changes", [{"parent_purchase_unit": "卷"}, {"amount": None}, {"declared_quantity": D(2)}]
)
def test_incomparable_or_missing_purchase_data_blocks_both_ratios(changes):
    result = declared_margin(
        {**CUSTOMS, "declared_quantity": D(1)},
        [{**row(quantity="1", gross="100"), **changes}],
        ORDERS,
        SALES,
    )
    assert result["margin"] is result["gross_margin"] is None
    assert margin_fields(result)["margin"] == margin_fields(result)["grossMargin"] == ""
