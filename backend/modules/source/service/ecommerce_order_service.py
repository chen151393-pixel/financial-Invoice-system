"""电商开票单元生成：海关审核通过后，按 PO/箱单来源行派生子采购单与行。

使用稳定 ID（poLineId/packingLineId）分组；数量取 allocatedQuantity，
拆分金额按 allocatedQuantity / quantity 计算。来源缺失时阻止生成任务。
"""

import hashlib
from collections import defaultdict
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

from backend.core.errors import ApiError
from backend.core.names import normalize_name

from ..dao import (
    logistics_declaration_dao,
    logistics_declaration_source_dao,
    purchase_order_dao,
    supplier_dao,
)
from ..policy.logistics_invoicing_policy import invoicing_issues
from ..public import EcommerceInvoicingReady, EcommerceOrderLine

CENT = Decimal("0.01")


def ecommerce_identity(logistics_declaration_id, order_no, supplier_id=None):
    """电商子采购单的合成身份：同一物流来源下同一单号唯一，跨柜同 PO 号不会互相覆盖。"""
    identity = f"ecom:{logistics_declaration_id}:{order_no}"
    if supplier_id:
        digest = hashlib.sha256(f"{order_no}:{supplier_id}".encode()).hexdigest()
        return f"ecom:{logistics_declaration_id}:{digest}"
    return identity


def _decimal(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _allocated_amount(source):
    """拆分金额 = 全额含税金额 × allocatedQuantity / quantity；不可拆分时返回 None。"""
    amount = _decimal(source.get("tax_included_amount"))
    quantity = _decimal(source.get("quantity"))
    allocated = _decimal(source.get("allocated_quantity"))
    if amount is None or quantity is None or quantity <= 0 or allocated is None:
        return None
    if allocated == quantity:
        return amount
    with localcontext() as precision:
        precision.prec = 40
        return (amount * allocated / quantity).quantize(CENT, rounding=ROUND_HALF_UP)


def _row_map(snapshot):
    return {
        str(row.get("sequence") or ""): row
        for row in snapshot.get("rows") or []
        if row.get("sequence") is not None
    }


def _publish(events, connection, order_id, head, event, order_no, currency, supplier_id, lines, now):
    events.publish(
        connection,
        EcommerceInvoicingReady(
            purchase_order_id=order_id,
            declaration_no=event.declaration_no,
            logistics_declaration_id=event.logistics_declaration_id,
            approval_id=event.approval_id,
            source_scope=head["scope_key"],
            order_no=order_no,
            currency=currency,
            supplier_id=supplier_id,
            company_id=None,
            approved_by=event.approved_by,
            lines=tuple(lines),
        ),
    )


def _from_sources(connection, event, events, head, source_rows, now):
    rows = _row_map(head["snapshot"] or {})
    existing = purchase_order_dao.ecommerce_orders(connection, head["id"])
    used = set()
    groups = defaultdict(list)
    for source in source_rows:
        order_no = source["purchase_order_no"] or source["packing_line_id"]
        groups[(order_no, source["supplier"] or "")].append(source)

    for (order_no, supplier_name), group in groups.items():
        supplier_id = supplier_dao.resolve_ecommerce(connection, supplier_name, now)
        lines, event_lines = [], []
        for source in group:
            row = rows.get(str(source["line_no"])) or {}
            quantity = _decimal(source.get("allocated_quantity"))
            if quantity is None:
                quantity = _decimal(source.get("quantity"))
            amount = _allocated_amount(source)
            lines.append(
                {
                    "source_line_key": source["packing_line_id"],
                    "line_no": source["line_no"],
                    "item_code": source.get("sku_code") or None,
                    "item_name": row.get("declarationName") or source.get("sku_code") or order_no,
                    "item_name_normalized": normalize_name(
                        row.get("declarationName") or source.get("sku_code") or order_no
                    )
                    or None,
                    "declaration_name": row.get("declarationName") or None,
                    "specification": row.get("model") or None,
                    "quantity": quantity,
                    "unit": source.get("unit") or None,
                    "declared_quantity": _decimal(row.get("quantity")),
                    "declared_unit": row.get("declarationUnit") or None,
                    "unit_price": _decimal(source.get("tax_included_unit_price")),
                    "amount": amount,
                    "amount_status": "matched" if amount is not None else "source_missing",
                    "is_active": True,
                }
            )
        identity = ecommerce_identity(head["id"], order_no, supplier_id)
        old = existing.get(identity) or existing.get(ecommerce_identity(head["id"], order_no))
        if old:
            actual = purchase_order_dao.lines(connection, [old["id"]])
            fields = (
                "source_line_key",
                "quantity",
                "unit",
                "amount",
                "unit_price",
                "item_name",
                "specification",
            )

            def signature(line):
                return tuple(line[key] for key in fields)

            if (
                old["supplier_id"] != supplier_id
                or old["business_line"] != "ecommerce"
                or old["currency"] != "CNY"
                or not old["is_active"]
                or sorted(map(signature, actual), key=str) != sorted(map(signature, lines), key=str)
            ):
                raise ApiError(409, "已有电商子采购与当前物流来源不一致，请核实版本后恢复，未覆盖原单")
            order_id, line_ids = old["id"], [line["id"] for line in actual]
            lines = actual
        else:
            order_id, line_ids = purchase_order_dao.insert_ecommerce_order(
                connection,
                {
                    "ns_account": head["scope_key"],
                    # 电商单没有 NS 身份：用物流来源主键与 PO 号组成合成身份，跨柜同 PO 也不会互相覆盖
                    "ns_internal_id": identity,
                    "business_line": "ecommerce",
                    "logistics_declaration_id": head["id"],
                    "order_no": order_no,
                    "supplier_id": supplier_id,
                    "company_id": None,
                    "currency": "CNY",
                    "parent_relation_status": "no_parent",
                    "detail_status": "complete",
                    "is_active": True,
                    "synced_at": now,
                },
                lines,
                now,
            )
        used.add(order_id)
        for line_id, line in zip(line_ids, lines, strict=True):
            event_lines.append(
                EcommerceOrderLine(
                    purchase_line_id=line_id,
                    quantity=line["quantity"],
                    unit=line["unit"],
                    amount=line["amount"],
                )
            )
        _publish(events, connection, order_id, head, event, order_no, "CNY", supplier_id, event_lines, now)
    if {order["id"] for order in existing.values()} - used:
        raise ApiError(409, "已有电商子采购不在当前来源范围内，请核实，未重复生成任务")


def on_ecommerce_approved(connection, event, *, events):
    """生成电商子采购单与子采购行，随后发布 EcommerceInvoicingReady 进入开票任务。"""
    heads = logistics_declaration_dao.heads_by_ids(connection, [event.logistics_declaration_id])
    if not heads:
        raise ApiError(409, "物流开票来源不存在，未生成任务")
    head = heads[0]
    if not head["is_active"]:
        raise ApiError(409, "物流开票来源已失效，未生成任务")
    issues = invoicing_issues(head["snapshot"] or {})
    if issues:
        raise ApiError(409, f"物流开票来源缺少必要数据：{'；'.join(issues[:3])}，未生成开票任务")
    now = datetime.now(UTC).replace(tzinfo=None)
    sources = logistics_declaration_source_dao.ensure_snapshot(
        connection, head["id"], head["version_id"], (head["snapshot"] or {}).get("rows"), now
    )
    if not sources:
        raise ApiError(409, "物流开票来源明细为空，未生成任务")
    _from_sources(connection, event, events, head, sources, now)
