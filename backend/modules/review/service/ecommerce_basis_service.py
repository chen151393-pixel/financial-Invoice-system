"""电商双审：财务审核后冻结整批子采购行，恢复时只复用完全一致的证据。"""

from datetime import UTC, datetime

from backend.core.errors import ApiError
from backend.modules.source.public import purchase_lines

from ..dao import ecommerce_finance_dao, purchase_basis_dao
from ..policy.ecommerce_invoicing_policy import ecommerce_invoicing_title
from ..public import EcommerceBasesReady, EcommerceBasisLine, PurchaseBasisInvalidated, PurchaseBasisRestored
from .basis_reader import current_bases, current_logistics, logistics_refs
from .purchase_basis_service import _digest


def invalidate_changed(connection, numbers, events):
    """回执换版、物流更正或撤回后，将历史收票转入待复核并保留原额度占用。"""
    ids = purchase_basis_dao.ecommerce_lines(connection, numbers, "active")
    if not ids:
        return
    current = current_bases(connection, ids, lock=True)
    changed = [basis for basis in current.values() if not basis["source_current"]]
    if changed:
        purchase_basis_dao.set_status(
            connection, [b["id"] for b in changed], "review_required", datetime.now(UTC).replace(tzinfo=None)
        )
        events.publish(
            connection,
            PurchaseBasisInvalidated(
                tuple(b["purchase_line_id"] for b in changed), "电商海关回执或物流来源已变化，请核实开票依据"
            ),
        )


def restore_unchanged(connection, numbers, events):
    """来源短暂缺失后原样返回时恢复原依据；审核版本、来源摘要和子采购须与冻结时全部一致。"""
    ids = purchase_basis_dao.ecommerce_lines(connection, numbers, "review_required")
    if not ids:
        return
    restored = [basis for basis in current_bases(connection, ids, lock=True).values() if basis["restorable"]]
    if restored:
        purchase_basis_dao.set_status(
            connection, [b["id"] for b in restored], "active", datetime.now(UTC).replace(tzinfo=None)
        )
        events.publish(
            connection,
            PurchaseBasisRestored(
                tuple(b["purchase_line_id"] for b in restored),
                "物流来源已恢复且开票字段未变化，沿用原开票依据",
            ),
        )


def _values(event, order, line, source, head):
    if not source or not source["company_name"]:
        raise ApiError(409, "电商子采购来源或采购抬头缺失，不能冻结开票依据")
    if (
        not source["active"]
        or source["business_line"] != "ecommerce"
        or source["logistics_declaration_id"] != head["id"]
        or source["ns_account"] != event.source_scope
        or source["order_no"] != order.order_no
        or source["purchase_order_id"] != order.purchase_order_id
        or not order.supplier_id
        or source["supplier_id"] != order.supplier_id
        or source["company_id"] != order.company_id
        or source["currency"] != order.currency
        or order.currency != "CNY"
        or (source["quantity"], source["unit"], source["amount"]) != (line.quantity, line.unit, line.amount)
        or not source["unit"]
        or any(source[k] is None or source[k] <= 0 for k in ("unit_price", "quantity", "amount"))
    ):
        raise ApiError(409, "电商子采购身份、数量、单位、含税单价或金额不一致，无法冻结开票依据")
    fields = ("purchase_order_id", "supplier_id", "company_id", "currency", "quantity", "unit", "amount")
    values = {key: source[key] for key in fields}
    values.update(
        purchase_line_id=line.purchase_line_id,
        unit_price=source["unit_price"],
        customs_approval_id=event.approval_id,
        currency_source="logistics_cny",
        source_sha256=source["digest"],
        source_refs=logistics_refs(head),
    )
    return values


def finance_digest(approval_id, head, sources):
    return _digest(
        [approval_id, logistics_refs(head), sorted((key, row["digest"]) for key, row in sources.items())]
    )


def on_ecommerce_orders_ready(connection, event, *, events):
    pair = current_logistics(connection, [event.approval_id]).get(event.approval_id)
    if not pair:
        raise ApiError(409, "电商海关审核或物流来源已变化，请刷新核实")
    _, head = pair
    # source 可能刚按更正后的物流来源换版子采购行；先让旧依据失效，台账中的已收记录同步转为待复核。
    # 内容未变但曾被标为待复核的依据在此恢复，避免同一审核版本重复提交时一直受阻。
    invalidate_changed(connection, [event.declaration_no], events)
    restore_unchanged(connection, [event.declaration_no], events)
    if (
        head["id"] != event.logistics_declaration_id
        or head["scope_key"] != event.source_scope
        or head["declaration_no"] != event.declaration_no
    ):
        raise ApiError(409, "电商来源与原海关审核不一致")
    rows = [(order, line) for order in event.orders for line in order.lines]
    ids = [line.purchase_line_id for _, line in rows]
    if not ids or len(set(ids)) != len(ids) or any(not o.lines for o in event.orders):
        raise ApiError(409, "电商子采购明细为空或重复，不能冻结开票依据")
    sources = purchase_lines(connection, ids, lock=True)
    # 首次海关审核仅校验并保留子采购。重复审核、恢复任务也必须通过财务版本校验。
    validated = [
        _values(event, order, line, sources.get(line.purchase_line_id), head) for order, line in rows
    ]
    finance = ecommerce_finance_dao.by_approvals(connection, [event.approval_id]).get(event.approval_id)
    if not finance:
        return
    if finance["purchase_sha256"] != finance_digest(event.approval_id, head, sources):
        raise ApiError(409, "财务审核后采购明细或物流版本已变化，未生成任务")
    purchase_title = ecommerce_invoicing_title(head["customs_title"])
    if not purchase_title:
        return
    current = purchase_basis_dao.current(connection, ids, lock=True)
    now = datetime.now(UTC).replace(tzinfo=None)
    frozen = []
    for (order, line), values in zip(rows, validated, strict=True):
        key = line.purchase_line_id
        digest = _digest(values)
        old = current.get(key)
        if (
            old
            and old["status"] == "active"
            and old["basis_sha256"] == digest
            and all(old[k] == v for k, v in values.items())
        ):
            basis_id = old["id"]
        elif old and old["customs_approval_id"] == event.approval_id:
            # 同一海关审核版本只能冻结一份依据；内容不同说明数据异常，不覆盖。
            raise ApiError(409, "电商开票依据已变化，请核实版本，未覆盖已有依据或任务")
        else:
            if old:
                # 回执或物流更正后的重新审核：旧版依据保留为历史，按新审核版本换版。
                purchase_basis_dao.set_status(connection, [old["id"]], "superseded", now)
            values.update(
                revision=purchase_basis_dao.next_revision(connection, key),
                status="active",
                basis_sha256=digest,
                approved_by=finance["approved_by"],
                approved_at=finance["approved_at"],
            )
            basis_id = purchase_basis_dao.insert_basis(connection, values, now)
        frozen.append(
            EcommerceBasisLine(
                purchase_line_id=key,
                purchase_basis_id=basis_id,
                purchase_order_id=order.purchase_order_id,
                supplier_id=order.supplier_id,
                company_id=order.company_id,
                currency=order.currency,
                quantity=line.quantity,
                unit=line.unit,
                amount=line.amount,
            )
        )
    events.publish(
        connection,
        EcommerceBasesReady(
            approval_id=event.approval_id,
            logistics_declaration_id=event.logistics_declaration_id,
            declaration_no=event.declaration_no,
            source_scope=event.source_scope,
            approved_by=event.approved_by,
            lines=tuple(frozen),
            purchase_title=purchase_title,
        ),
    )
