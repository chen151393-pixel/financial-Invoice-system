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
        ("120", "100", "20.00", "16.67"),
        ("100", "120", "-16.67", "-20.00"),
        ("300", "100", "200.00", "66.67"),
        ("100", "100", "0.00", "0.00"),
        ("99.9999", "100", "0.00", "0.00"),
    ],
)
def test_two_ratios_use_their_own_denominators_and_preserve_precision(declared, cost, margin, gross):
    customs = {**CUSTOMS, "currency": "CNY", "declared_quantity": D(1), "declared_unit_price": D(declared)}
    # 大数量让分级金额保留微小单价差；采购数量不取报关数量。
    purchase = {**row(quantity="1000000", gross=str(D(cost) * 1000000), tax="0"), "declared_quantity": D(1)}
    result = declared_margin(customs, [purchase], ORDERS, SALES)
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
    assert margin_fields(result)["grossMargin"] == "100.00%"
    assert margin_fields(result)["margin"] == ""
    reasons = auto_review_reasons("pending", False, 0, purchases, True, [result])
    assert len(reasons) == 1 and "采购单价为 0" in reasons[0]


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
