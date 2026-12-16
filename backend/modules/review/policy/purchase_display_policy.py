"""同一报关行内的采购展示合并；保留原行，不参与审核冻结与关联定位。"""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal


def number(value):
    if value is None:
        return ""
    return format(value, "f").rstrip("0").rstrip(".") if "." in format(value, "f") else str(value)


def total(rows, field):
    if any(row[field] in (None, "") for row in rows):
        return None
    return sum((Decimal(row[field]) for row in rows), Decimal(0))


def display_unit_price(amount, quantity, *, places=3):
    """按展示数量计算含税单价，按指定小数位四舍五入。"""
    if amount is None or quantity is None or quantity <= 0:
        return ""
    scale = Decimal(1).scaleb(-places)
    return format((amount / quantity).quantize(scale, rounding=ROUND_HALF_UP), f".{places}f")


def contract_subtotal(sources):
    """拆开展示时保留来源金额精度，避免多张 PO 分别舍入导致合计变化。"""
    quantity, amount = total(sources, "quantity"), total(sources, "amount")
    if amount is None:
        amount_text = None
    else:
        cents = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        amount_text = format(cents, ".2f") if cents == amount else number(amount)
    return {
        "quantity": number(quantity) if quantity is not None else None,
        "amount": amount_text,
        "unitPrice": display_unit_price(amount, quantity, places=2) or None,
    }


def format_skus(codes):
    return "、".join(dict.fromkeys(code for value in codes if (code := (value or "").strip())))


def group_ecommerce_purchases(rows, po_by_line):
    """仅合并同一已核实报关项内属于同一原 PO 的采购。"""
    groups = defaultdict(list)
    for row in rows:
        name = (row["declaration_name"] or row["item_name"] or "").strip()
        unit = (row["unit"] or "").strip()
        key = (row["supplier_id"], name, unit, row["currency"], po_by_line.get(str(row["id"])))
        if not all(key):
            key += (row["id"],)
        groups[key].append(row)

    for members in groups.values():
        first = members[0]
        if len(members) == 1:
            yield first, []
            continue
        quantity, amount = total(members, "quantity"), total(members, "amount")
        price = None
        if quantity is not None and all(row["quantity"] > 0 for row in members):
            price = display_unit_price(amount, quantity) or None
        yield (
            {
                **first,
                "id": f"group-{first['id']}",
                "order_no": "、".join(dict.fromkeys(row["order_no"] for row in members)),
                "source_line_key": "",
                "item_code": format_skus(row["item_code"] for row in members),
                "specification": first["specification"]
                if len({row["specification"] for row in members}) == 1
                else "多种",
                "quantity": quantity,
                "amount": amount,
                "unit_price": price,
            },
            members,
        )


def group_purchase_lines(lines):
    groups = defaultdict(list)
    for line in lines:
        # 口径、币种与母单也须相同；关键字段缺失时不把未知来源合在一起。
        fields = ("child", "supplier", "name", "unit", "purchaseUnit", "currency", "scope", "parent")
        key = tuple(line[field] for field in fields)
        if not all(
            line[field] for field in ("child", "supplier", "name", "unit", "purchaseUnit", "currency")
        ):
            key += (line["id"],)
        groups[key].append(line)
    result = []
    for members in groups.values():
        first = members[0]
        if len(members) == 1:
            result.append({**first, "members": []})
            continue
        quantity, amount = total(members, "quantity"), total(members, "amount")
        purchase_quantity = total(members, "purchaseQuantity")
        price = (
            display_unit_price(amount, quantity)
            if quantity is not None and all(Decimal(row["quantity"]) > 0 for row in members)
            else ""
        )
        models = list(dict.fromkeys(row["model"] for row in members if row["model"]))
        result.append(
            {
                **first,
                "id": f"group-{first['id']}",
                "quantity": number(quantity),
                "purchaseQuantity": number(purchase_quantity),
                "amount": number(amount),
                "price": price,
                "model": "、".join(models),
                "note": f"合并 {len(members)} 条原始采购行；合并单价 = 含税总金额 / 总报关数量，四舍五入保留两位小数。"
                + ("金额或数量缺失，或数量非正数，无法计算合并单价。" if not price else ""),
                "members": members,
            }
        )
    return result
