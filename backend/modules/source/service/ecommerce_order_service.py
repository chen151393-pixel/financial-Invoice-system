"""电商海关审核按物流报关单和供应商建单，保留箱单行作为逐行冻结及收票的依据。"""

import hashlib
from collections import defaultdict
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

from backend.core.errors import ApiError
from backend.core.names import normalize_name

from ..dao import (
    company_dao,
    logistics_declaration_dao,
    logistics_declaration_source_dao,
    purchase_order_dao,
    supplier_dao,
)
from ..policy.logistics_invoicing_policy import invoicing_issues
from ..public import EcommerceInvoicingReady, EcommerceOrder, EcommerceOrderLine

CENT = Decimal("0.01")


def _legacy_identity(logistics_declaration_id, order_no, supplier_id=None):
    """恢复按 PO 拆单的两种历史身份，不重排原任务和收票。"""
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


def _groups(connection, head, source_rows, existing, now):
    legacy_suppliers = {row["supplier_id"] for key, row in existing.items() if key.startswith("ecom:")}
    if any(
        row["supplier_id"] in legacy_suppliers
        for key, row in existing.items()
        if key.startswith("ecom-supplier:")
    ):
        raise ApiError(409, "已有电商子采购单拆分规则不一致，请核实后恢复")
    suppliers = {}
    groups = defaultdict(list)
    for source in source_rows:
        name = source["supplier"].strip()
        if name not in suppliers:
            suppliers[name] = supplier_dao.resolve_ecommerce(connection, name, now)
        supplier_id = suppliers[name]
        po = source["purchase_order_no"] if supplier_id in legacy_suppliers else None
        groups[(supplier_id, po)].append(source)

    if any(supplier_id not in legacy_suppliers for supplier_id, _ in groups):
        title = (head["customs_title"] or "").strip()
        if not title or len(title) > 255:
            raise ApiError(409, "电商采购抬头缺失或过长，无法生成子采购单")
        # 物流环境和完整采购抬头独立建档，不通过模糊名称关联 NS 公司。
        company_id = company_dao.upsert(
            connection,
            head["scope_key"],
            {"name": title, "ns_internal_id": "ecom-buyer:" + hashlib.sha256(title.encode()).hexdigest()},
            now,
        )
    for (supplier_id, po), group in groups.items():
        if supplier_id in legacy_suppliers:
            identity = _legacy_identity(head["id"], po, supplier_id)
            old = existing.get(identity) or existing.get(_legacy_identity(head["id"], po))
            if not old:
                raise ApiError(409, "历史电商采购来源已变化，无法恢复原单")
            yield old["ns_internal_id"], po, supplier_id, old["company_id"], group
        else:
            key = f"{head['id']}-{supplier_id}"
            yield f"ecom-supplier:{key}", f"EC-{key}", supplier_id, company_id, group


def _from_sources(connection, event, events, head, source_rows, now):
    rows = _row_map(head["snapshot"] or {})
    # 已退役的旧 PO 保留供历史追溯，恢复当前任务时按供应商识别仍在使用的拆单规则。
    existing = {
        key: row
        for key, row in purchase_order_dao.ecommerce_orders(connection, head["id"]).items()
        if row["is_active"] or not key.startswith("ecom:")
    }
    used = set()
    orders = []
    for identity, order_no, supplier_id, company_id, group in _groups(
        connection, head, source_rows, existing, now
    ):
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
        old = existing.get(identity)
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
                or old["company_id"] != company_id
                or old["order_no"] != order_no
                or old["ns_account"] != head["scope_key"]
                or old["business_line"] != "ecommerce"
                or old["currency"] != "CNY"
                or not old["is_active"]
            ):
                raise ApiError(409, "已有电商子采购与当前物流来源不一致，请核实版本后恢复，未覆盖原单")
            order_id = old["id"]
            if sorted(map(signature, actual), key=str) == sorted(map(signature, lines), key=str):
                line_ids = [line["id"] for line in actual]
                lines = actual
            elif identity.startswith("ecom:"):
                # 按 PO 拆单的历史单据只恢复原明细，不随物流更正改写。
                raise ApiError(409, "历史电商子采购与当前物流来源不一致，请核实版本后恢复，未覆盖原单")
            else:
                # 物流更正经海关重新审核后，同一供应商的子采购单保留身份，行内容随当前来源换版；
                # 旧开票依据和任务由 review、task 在同一事务中替代，不在此处覆盖历史。
                line_ids = purchase_order_dao.replace_ecommerce_lines(connection, order_id, lines, now)
        else:
            order_id, line_ids = purchase_order_dao.insert_ecommerce_order(
                connection,
                {
                    "ns_account": head["scope_key"],
                    "ns_internal_id": identity,
                    "business_line": "ecommerce",
                    "logistics_declaration_id": head["id"],
                    "order_no": order_no,
                    "supplier_id": supplier_id,
                    "company_id": company_id,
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
        orders.append(EcommerceOrder(order_id, order_no, "CNY", supplier_id, company_id, tuple(event_lines)))
    if {order["id"] for order in existing.values()} - used:
        raise ApiError(409, "已有电商子采购不在当前来源范围内，请核实，未重复生成任务")
    events.publish(
        connection,
        EcommerceInvoicingReady(
            declaration_no=event.declaration_no,
            logistics_declaration_id=event.logistics_declaration_id,
            approval_id=event.approval_id,
            source_scope=head["scope_key"],
            approved_by=event.approved_by,
            orders=tuple(orders),
        ),
    )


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
