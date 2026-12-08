"""以实际海关行为合同明细，用已核实的行关联汇总采购金额；不按同名猜测归属。"""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

from backend.core.errors import ApiError

CENT = Decimal("0.01")


def number(value):
    if isinstance(value, (float, bool)) or value is None or value == "":
        raise ApiError(409, "合同明细数量或含税金额缺失、精度无效，未生成合同")
    try:
        parsed = Decimal(value)
        if not parsed.is_finite() or parsed.copy_abs() >= Decimal("1e13"):
            raise InvalidOperation
        return parsed
    except (InvalidOperation, ValueError, TypeError):
        raise ApiError(409, "合同明细数量或含税金额无效，未生成合同") from None


def money(value):
    return format(value.quantize(CENT, rounding=ROUND_HALF_UP), ".2f")


def _unmapped():
    raise ApiError(409, "海关行与子采购明细缺少明确对应关系或存在歧义，请同步并核实后生成合同")


def _purchases(data, source):
    orders = [order for order in source["orders"] if str(order["ns_internal_id"]) == str(data["ns_id"])]
    if len(orders) != 1:
        _unmapped()
    order = orders[0]
    supplier = data["head"].get("custrecord_swc_subpo_vendor") or {}
    company = data["parent"].get("class") or data["head"].get("custrecord_swc_subpo_class") or {}
    if (
        order.get("supplier_name") is not None
        and order["supplier_name"] != supplier.get("refName")
        or order.get("company_name") is not None
        and order["company_name"] != company.get("refName")
    ):
        raise ApiError(409, "NS 供应商或公司抬头与当前已同步依据不同，请重新同步审核后生成合同")
    local = [row for row in source["purchase_lines"] if row["purchase_order_id"] == order["id"]]
    live = {str(row["id"]): row for row in data["lines"]}
    if (
        not local
        or len(local) != len(live)
        or len(live) != len(data["lines"])
        or {str(row["source_line_key"]) for row in local} != set(live)
    ):
        _unmapped()
    result = {}
    for row in local:
        current = live[str(row["source_line_key"])]
        amount, quantity = number(current.get("amount")), number(current.get("quantity"))
        if amount < 0 or quantity <= 0:
            raise ApiError(409, "合同采购金额不能为负数，采购数量必须为正数")
        if (
            amount != number(row.get("amount"))
            or quantity != number(row.get("declared_quantity"))
            or current.get("name") != row.get("declaration_name")
        ):
            raise ApiError(409, "NS 子采购明细与当前已同步依据不同，请重新同步审核后生成合同")
        result[row["id"]] = {"amount": amount, "quantity": quantity}
    return order["id"], result


def _groups(context, source, selected_ns):
    customs = {row["item_no"]: row for row in context["customs_lines"]}
    ns = {row["id"]: row for row in source["customs_lines"]}
    if len(customs) != len(context["customs_lines"]):
        _unmapped()
    groups, by_ns, seen_items = {}, {}, set()
    for index, group in enumerate(context["groups"]):
        ids = [row["id"] for row in group["ns_lines"]]
        items = group["items"]
        if not selected_ns.intersection(ids) or not items:
            continue
        if (
            len(ids) != len(set(ids))
            or len(items) != len(set(items))
            or any(identity not in ns or identity in by_ns for identity in ids)
            or any(item not in customs or item in seen_items for item in items)
        ):
            _unmapped()
        for row in group["ns_lines"]:
            original = ns[row["id"]]
            if number(row.get("quantity")) != number(original.get("declared_quantity")) or row.get(
                "name"
            ) != original.get("declaration_name"):
                raise ApiError(409, "海关比对依据已变化，请重新核实海关审核后生成合同")
        if len(ids) > 1 and len(items) > 1:
            # 审核只确认了总量相同，不能据此推断不同采购价格该分给哪个海关项。
            _unmapped()
        quantity = sum((number(ns[identity].get("declared_quantity")) for identity in ids), Decimal(0))
        if len(items) > 1:
            rows = [customs[item] for item in items]
            if (
                len({(row["name"], row["unit"]) for row in rows}) != 1
                or {row.get("unit") for row in group["ns_lines"]} != {rows[0]["unit"]}
                or quantity != sum((number(row["quantity"]) for row in rows), Decimal(0))
            ):
                _unmapped()
        groups[index] = {
            "ns_ids": ids,
            "items": items,
            "quantity": quantity,
            "units": {row["unit"] for row in group["ns_lines"]},
        }
        by_ns.update((identity, index) for identity in ids)
        seen_items.update(items)
    return customs, groups, by_ns


def _split(amount, weights):
    """按已明确对应的数量比例分摊到分，末行承接尾差，不能平均分摊或重复计价。"""
    if not weights or any(weight <= 0 for weight in weights):
        raise ApiError(409, "海关成交数量缺失或非正数，不能生成合同单价")
    total = sum(weights, Decimal(0))
    remaining = Decimal(money(amount))
    parts = []
    for weight in weights[:-1]:
        part = (amount * weight / total).quantize(CENT, rounding=ROUND_HALF_UP)
        # 极小金额的多行舍入不能让末行变为负数。
        part = min(part, remaining)
        parts.append(part)
        remaining -= part
    return [*parts, remaining]


def _amounts(source, order_id, purchases, groups, by_ns):
    links = [
        link
        for link in source["links"]
        if link.get("purchase_line_id") is not None and link.get("customs_line_id") in by_ns
    ]
    owners, members, lines = defaultdict(set), defaultdict(set), defaultdict(set)
    for link in links:
        group_id = by_ns[link["customs_line_id"]]
        owners[group_id].add(link["purchase_order_id"])
        members[group_id].add(link["purchase_line_id"])
        lines[group_id].add(link["customs_line_id"])
    group_amounts = defaultdict(lambda: Decimal(0))
    for identity, purchase in purchases.items():
        targets = sorted(
            {
                by_ns[link["customs_line_id"]]
                for link in links
                if link["purchase_order_id"] == order_id and link["purchase_line_id"] == identity
            }
        )
        if not targets:
            _unmapped()
        for target in targets:
            if (
                owners[target] != {order_id}
                or not members[target] <= purchases.keys()
                or lines[target] != set(groups[target]["ns_ids"])
            ):
                raise ApiError(409, "同一海关行包含其他子采购或未关联来源，请明确供应商及数量归属后生成合同")
        if len(targets) == 1:
            group_amounts[targets[0]] += purchase["amount"]
            continue
        # 一条采购行拆给多条独立 NS 行时，须由该行独占这些来源，且报关数量合计相等。
        weights = [groups[target]["quantity"] for target in targets]
        units = set().union(*(groups[target]["units"] for target in targets))
        if (
            any(members[target] != {identity} for target in targets)
            or len(units) != 1
            or sum(weights, Decimal(0)) != purchase["quantity"]
        ):
            _unmapped()
        for target, amount in zip(targets, _split(purchase["amount"], weights), strict=True):
            group_amounts[target] += amount
    return group_amounts


def build_items(data):
    context = data.get("contract_context") or {}
    source = context.get("source")
    if not source or not context.get("customs_lines") or not context.get("groups"):
        raise ApiError(409, "缺少实际海关报关明细或逐行比对依据，未生成采购合同")
    with localcontext() as precision:
        precision.prec = 40
        order_id, purchases = _purchases(data, source)
        selected_ns = {
            link["customs_line_id"]
            for link in source["links"]
            if link.get("purchase_order_id") == order_id and link.get("purchase_line_id") in purchases
        }
        customs, groups, by_ns = _groups(context, source, selected_ns)
        if not selected_ns <= by_ns.keys():
            _unmapped()
        group_amounts = _amounts(source, order_id, purchases, groups, by_ns)
        amounts = {}
        for identity, amount in group_amounts.items():
            targets = groups[identity]["items"]
            for target, part in zip(
                targets, _split(amount, [number(customs[item]["quantity"]) for item in targets]), strict=True
            ):
                amounts[target] = part
        total = sum((row["amount"] for row in purchases.values()), Decimal(0))
        if sum(amounts.values(), Decimal(0)) != Decimal(money(total)):
            raise ApiError(409, "合同采购金额精度无法逐行对齐，请核实来源金额")
        result = []
        for row in context["customs_lines"]:
            if row["item_no"] not in amounts:
                continue
            quantity = number(row["quantity"])
            if not row.get("name") or not row.get("unit") or quantity <= 0:
                raise ApiError(409, "海关商品名称、成交单位缺失或成交数量非正数，未生成合同")
            amount = amounts[row["item_no"]]
            result.append(
                {
                    "number": str(len(result) + 1),
                    "declareName": row["name"],
                    "specification": row.get("specification") or "",
                    "packaging": "",
                    "quantity": format(quantity.normalize(), "f"),
                    "unit": row["unit"],
                    "amount": money(amount),
                    "unitPrice": money(amount / quantity),
                }
            )
        return result
