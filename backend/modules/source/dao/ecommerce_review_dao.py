"""电商核对读取物流最终版，以及同一环境生成的有效子采购。"""

from sqlalchemy import case, distinct, func, or_, select

from ..entity import logistics_declarations as heads
from ..entity import purchase_order_lines as lines
from ..entity import purchase_orders as orders
from ..entity import suppliers


def _current(scope, protocol):
    return (
        heads.c.scope_key == scope,
        heads.c.protocol == protocol,
        heads.c.is_active.is_(True),
    )


def _purchases(scope):
    return (
        orders.c.ns_account == scope,
        orders.c.business_line == "ecommerce",
        orders.c.is_active.is_(True),
        lines.c.is_active.is_(True),
    )


def _contains(column, terms):
    return [column.contains(term, autoescape=True) for term in terms]


def listing(
    connection, scope, protocol, *, document, title, supplier, order_no, start, end, status, page, size
):
    loading_date = heads.c.snapshot["actualLoadingDate"].as_string()
    filters = list(_current(scope, protocol))
    if document:
        filters.append(
            or_(*_contains(heads.c.declaration_no, document), *_contains(heads.c.container_no, document))
        )
    if title:
        filters.append(or_(*_contains(heads.c.customs_title, title)))
    if start:
        filters.append(loading_date >= start)
    if end:
        filters.append(loading_date <= end)

    purchase = (
        select(orders.c.id)
        .join(lines, lines.c.purchase_order_id == orders.c.id)
        .where(*_purchases(scope), orders.c.logistics_declaration_id == heads.c.id)
        .correlate(heads)
    )
    generated = purchase.exists()
    matched_purchase = purchase
    if order_no:
        matched_purchase = matched_purchase.where(or_(*_contains(orders.c.order_no, order_no)))
    if supplier:
        matched_purchase = matched_purchase.join(suppliers, suppliers.c.id == orders.c.supplier_id).where(
            or_(*_contains(suppliers.c.name, supplier), *_contains(suppliers.c.display_name, supplier))
        )
    if supplier or order_no:
        filters.append(matched_purchase.exists())

    total, ready = connection.execute(
        select(func.count(), func.count(case((generated, 1)))).select_from(heads).where(*filters)
    ).one()
    counts = {"all": int(total), "generated": int(ready), "pending": int(total - ready)}
    if status != "all":
        filters.append(generated if status == "generated" else ~generated)
    pages = max(1, (counts[status] + size - 1) // size)
    page = min(page, pages)
    metrics = (
        select(
            orders.c.logistics_declaration_id.label("declaration_id"),
            func.count(distinct(orders.c.id)).label("order_count"),
            func.count(lines.c.id).label("line_count"),
        )
        .join(lines, lines.c.purchase_order_id == orders.c.id)
        .where(*_purchases(scope))
        .group_by(orders.c.logistics_declaration_id)
        .subquery()
    )
    query = (
        select(
            heads.c.id,
            heads.c.container_no,
            heads.c.declaration_no,
            heads.c.customs_title,
            heads.c.content_sha256,
            loading_date.label("loading_date"),
            func.coalesce(metrics.c.order_count, 0).label("order_count"),
            func.coalesce(metrics.c.line_count, 0).label("line_count"),
        )
        .outerjoin(metrics, metrics.c.declaration_id == heads.c.id)
        .where(*filters)
        .order_by(heads.c.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    return connection.execute(query).mappings().all(), counts, page, pages


def detail(connection, scope, protocol, declaration_id):
    head = (
        connection.execute(select(heads).where(*_current(scope, protocol), heads.c.id == declaration_id))
        .mappings()
        .first()
    )
    if head is None:
        return None, []
    query = (
        select(
            lines,
            orders.c.order_no,
            orders.c.supplier_id,
            orders.c.currency,
            func.coalesce(suppliers.c.display_name, suppliers.c.name).label("supplier_name"),
        )
        .select_from(
            orders.join(lines, lines.c.purchase_order_id == orders.c.id).outerjoin(
                suppliers, suppliers.c.id == orders.c.supplier_id
            )
        )
        .where(*_purchases(scope), orders.c.logistics_declaration_id == declaration_id)
        .order_by(orders.c.order_no, lines.c.id)
    )
    return dict(head), connection.execute(query).mappings().all()
