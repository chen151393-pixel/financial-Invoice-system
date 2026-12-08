"""组合剪枝与召回复用须保持 Decimal 精度、完整候选与唯一性。"""

from decimal import Decimal
from itertools import combinations
from random import Random

from backend.modules.matching.policy import order_group_policy
from backend.modules.matching.service import group_plan_service, proposal_service


def exhaustive(targets, contributions):
    eligible = [key for key, own in contributions.items() if set(own) <= set(targets)]
    found = []
    for size in range(1, len(eligible) + 1):
        for chosen in combinations(eligible, size):
            sums = {key: [Decimal(0), Decimal(0)] for key in targets}
            for order in chosen:
                for key, values in contributions[order].items():
                    for part in (0, 1):
                        sums[key][part] += values[part]
            if all(tuple(sums[key]) == value for key, value in targets.items()):
                found.append(chosen)
    return set(found[0]) if len(found) == 1 else None


def test_pruning_matches_exhaustive_decimal_search():
    random = Random(20261208)
    for _ in range(300):
        contributions = {
            order: {
                key: (Decimal(random.randint(1, 6)), Decimal(random.randint(1, 80)) / 100)
                for key in (1, 2, 3)
                if random.random() < 0.7
            }
            for order in range(random.randint(1, 8))
        }
        contributions = {key: own for key, own in contributions.items() if own}
        chosen = [key for key in contributions if random.random() < 0.5]
        targets = {
            key: tuple(
                sum((contributions[order].get(key, (0, 0))[part] for order in chosen), Decimal(0))
                for part in (0, 1)
            )
            for key in (1, 2)
        }
        if random.random() < 0.4:
            targets[1] = (targets[1][0], targets[1][1] + Decimal("0.01"))
        if not chosen or any(quantity <= 0 or amount <= 0 for quantity, amount in targets.values()):
            continue
        result = order_group_policy.choose(targets, contributions)
        assert (set(result) if result else None) == exhaustive(targets, contributions)


def test_insufficient_remaining_amount_does_not_enumerate_subsets():
    calls = 0

    class Contribution(dict):
        def items(self):
            nonlocal calls
            calls += 1
            return super().items()

    contributions = {key: Contribution({1: (Decimal(1), Decimal("0.01"))}) for key in range(24)}
    assert order_group_policy.choose({1: (Decimal(24), Decimal("0.25"))}, contributions) is None
    assert calls <= 24


def test_ambiguity_and_search_limits_are_preserved(monkeypatch):
    own = {1: (Decimal(1), Decimal("0.01"))}
    assert order_group_policy.choose(own, {1: own, 2: own}) is None
    assert order_group_policy.choose(own, {key: own for key in range(25)}) is None
    monkeypatch.setattr(order_group_policy, "MAX_NODES", 1)
    assert order_group_policy.choose(own, {1: own}) is None


def test_recall_reuses_equal_evidence_without_losing_later_sales_reference(monkeypatch):
    reference, supplier = group_plan_service.order_reference, group_plan_service.supplier_result
    calls = {"reference": 0, "supplier": 0}

    def count_reference(*args):
        calls["reference"] += 1
        return reference(*args)

    def count_supplier(*args):
        calls["supplier"] += 1
        return supplier(*args)

    monkeypatch.setattr(group_plan_service, "order_reference", count_reference)
    monkeypatch.setattr(group_plan_service, "supplier_result", count_supplier)
    line = {
        "purchase_order_id": 1,
        "order_no": "YE-AB20261208-P100-1",
        "parent_order_no": "YE-AB20261208-P100",
        "sales_order_no": "SO-1",
        "supplier_name": "测试供应商",
    }
    contexts = {key: dict(line) for key in range(1000)}
    contexts[1000] = {**line, "sales_order_no": "SO-2"}
    assert group_plan_service.recall_orders({"remark": "SO-2", "seller_name": "测试供应商"}, contexts) == (
        [1],
        "remark",
    )
    assert calls == {"reference": 2, "supplier": 1}
    assert group_plan_service.recall_orders(
        {"remark": "YE-ZZ20261208-P999-1", "seller_name": "测试供应商"}, contexts
    ) == ([], "missing")


def test_generate_without_eligible_items_does_not_read_recall_context(monkeypatch):
    monkeypatch.setattr(
        proposal_service,
        "read_invoices",
        lambda *_: [{"id": 1, "status": "normal", "detail_status": "complete", "items": []}],
    )
    monkeypatch.setattr(proposal_service.allocation_dao, "by_invoices", lambda *_: [])
    monkeypatch.setattr(proposal_service, "open_lines", lambda *_: [])

    def unexpected(*_, **__):
        raise AssertionError("无待匹配行时不应读取来源或执行组合搜索")

    monkeypatch.setattr(proposal_service, "purchase_lines", unexpected)
    monkeypatch.setattr(group_plan_service, "plan", unexpected)
    assert proposal_service.generate(None, [1], "测试") == 0
