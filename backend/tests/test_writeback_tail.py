"""票面尾差规则：上限、数量、说明与业务端边界。"""

from decimal import Decimal

import pytest
from backend.core.config import load_settings
from backend.modules.matching.policy.writeback_readiness import accept_tail

LIMIT = Decimal("1.00")


def case(*, total, amounts=("60", "40"), quantity="10", note="单价四舍五入", line="ecommerce"):
    items = [{"id": 1, "quantity": Decimal(quantity), "amount_including_tax": Decimal(total)}]
    rows = [
        {
            "id": index,
            "invoice_item_id": 1,
            "purchase_line_id": index,
            "quantity": Decimal(5),
            "amount": Decimal(amount),
            "review_note": note,
        }
        for index, amount in enumerate(amounts, 1)
    ]
    return items, rows, {row["id"]: {"business_line": line} for row in rows}


@pytest.mark.parametrize("total", ["100.01", "100.69", "101.00"])
def test_excess_within_limit_goes_to_the_largest_allocation(total):
    items, rows, contexts = case(total=total)
    adjusted, tail, issue = accept_tail(items, rows, contexts, LIMIT)
    gap = Decimal(total) - 100
    assert not issue and tail == {
        "amount": f"{gap:.2f}",
        "allocations": {"1": f"{gap:.2f}"},
        "note": "单价四舍五入",
    }
    assert [row["amount"] for row in adjusted] == [60 + gap, 40]
    # 只返回调整后的副本，不改已确认分配。
    assert [row["amount"] for row in rows] == [60, 40]


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"total": "101.01"}, "超过尾差上限 1.00 元"),
        ({"total": "100.52", "note": " "}, "审核说明"),
        ({"total": "100.52", "note": None}, "审核说明"),
        ({"total": "100.52", "quantity": "11"}, ""),
        ({"total": "99.48"}, ""),
        ({"total": "100.52", "line": "trade"}, ""),
        ({"total": "100"}, ""),
    ],
)
def test_other_differences_are_not_absorbed(changes, message):
    items, rows, contexts = case(**changes)
    adjusted, tail, issue = accept_tail(items, rows, contexts, LIMIT)
    assert adjusted is rows and tail is None
    assert message in issue if message else issue == ""


def test_limit_applies_to_the_whole_invoice():
    items, rows, contexts = case(total="60.60")
    items.append({"id": 2, "quantity": Decimal(5), "amount_including_tax": Decimal("40.60")})
    items[0]["quantity"], rows[1]["invoice_item_id"] = Decimal(5), 2
    _, tail, issue = accept_tail(items, rows, contexts, LIMIT)
    assert tail is None and "1.20" in issue


@pytest.mark.parametrize("limit, accepted", [("0", False), ("0.51", False), ("0.52", True), ("5", True)])
def test_limit_comes_from_configuration(limit, accepted):
    limit = load_settings({"WRITEBACK_TAIL_LIMIT_CNY": limit}).writeback_tail_limit_cny
    items, rows, contexts = case(total="100.52")
    _, tail, issue = accept_tail(items, rows, contexts, limit)
    assert bool(tail) is accepted
    assert accepted or f"上限 {limit:.2f} 元" in issue


def test_limit_defaults_to_one_yuan():
    assert load_settings({}).writeback_tail_limit_cny == LIMIT
    assert load_settings({"WRITEBACK_TAIL_LIMIT_CNY": ""}).writeback_tail_limit_cny == LIMIT


@pytest.mark.parametrize("raw", ["-1", "1.001", "abc", "1,00", "NaN"])
def test_invalid_limit_is_rejected(raw):
    with pytest.raises(ValueError, match="WRITEBACK_TAIL_LIMIT_CNY"):
        load_settings({"WRITEBACK_TAIL_LIMIT_CNY": raw})
