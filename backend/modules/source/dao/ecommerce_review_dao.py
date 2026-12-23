"""电商核对读取物流最终版，以及同一环境生成的有效子采购。"""

from collections import defaultdict

from sqlalchemy import distinct, func, or_, select

from ..entity import logistics_declarations as heads
from ..entity import purchase_order_lines as lines
from ..entity import purchase_orders as orders
from ..entity import suppliers
from .logistics_declaration_dao import BASIS_IDENTITY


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


def _purchase_query(scope):
    return (
        select(orders.c.id)
        .join(lines, lines.c.purchase_order_id == orders.c.id)
        .where(*_purchases(scope), orders.c.logistics_declaration_id == heads.c.id)
        .correlate(heads)
    )


def workbench_heads(connection, scope, protocol):
    """仅取有有效子采购的来源标识，不加载快照和采购明细。"""
    query = select(heads.c.id, heads.c.declaration_no, *BASIS_IDENTITY, heads.c.customs_title).where(
        *_current(scope, protocol), _purchase_query(scope).exists()
    )
    return connection.execute(query).mappings().all()


def listing(connection, scope, protocol, *, document, container, title, supplier, order_no, start, end):
    """返回匹配搜索条件的报关单头及是否已有有效采购行。"""
    loading_date = heads.c.snapshot["actualLoadingDate"].as_string()
    filters = list(_current(scope, protocol))
    if document:
        filters.append(
            or_(*_contains(heads.c.declaration_no, document), *_contains(heads.c.container_no, document))
        )
    if container:
        filters.append(or_(*_contains(heads.c.container_no, container)))
    if title:
        filters.append(or_(*_contains(heads.c.customs_title, title)))
    if start:
        filters.append(loading_date >= start)
    if end:
        filters.append(loading_date <= end)

    purchase = _purchase_query(scope)
    matched_purchase = purchase
    if order_no:
        matched_purchase = matched_purchase.where(or_(*_contains(orders.c.order_no, order_no)))
    if supplier:
        matched_purchase = matched_purchase.join(suppliers, suppliers.c.id == orders.c.supplier_id).where(
            or_(*_contains(suppliers.c.name, supplier), *_contains(suppliers.c.display_name, supplier))
        )
    if supplier or order_no:
        filters.append(matched_purchase.exists())

    query = (
        select(
            heads.c.id,
            heads.c.container_no,
            heads.c.declaration_no,
            heads.c.customs_title,
            *BASIS_IDENTITY,
            loading_date.label("loading_date"),
            purchase.exists().label("has_purchase_lines"),
        )
        .where(*filters)
        .order_by(heads.c.id.desc())
    )
    return connection.execute(query).mappings().all()


def purchase_counts(connection, scope, declaration_ids):
    """当前页才读取采购单数和有效明细数，供应商/订单搜索不缩小单张报关单的计数范围。"""
    if not declaration_ids:
        return {}
    query = (
        select(
            orders.c.logistics_declaration_id,
            func.count(distinct(orders.c.id)),
            func.count(lines.c.id),
        )
        .join(lines, lines.c.purchase_order_id == orders.c.id)
        .where(*_purchases(scope), orders.c.logistics_declaration_id.in_(declaration_ids))
        .group_by(orders.c.logistics_declaration_id)
    )
    return {
        declaration_id: (order_count, line_count)
        for declaration_id, order_count, line_count in connection.execute(query)
    }


def active_purchase_line_ids(connection, scope, declaration_ids):
    if not declaration_ids:
        return {}
    query = (
        select(orders.c.logistics_declaration_id, lines.c.id)
        .join(lines, lines.c.purchase_order_id == orders.c.id)
        .where(*_purchases(scope), orders.c.logistics_declaration_id.in_(declaration_ids))
    )
    result = defaultdict(list)
    for declaration_id, line_id in connection.execute(query):
        result[declaration_id].append(line_id)
    return dict(result)


def detail(connection, scope, protocol, declaration_id):
    columns = [column for column in heads.c if column.name not in ("version_id", "content_sha256")]
    head = (
        connection.execute(
            select(*columns, *BASIS_IDENTITY).where(*_current(scope, protocol), heads.c.id == declaration_id)
        )
        .mappings()
        .first()
    )
    if head is None:
        return None, []
    query = (
        select(
            lines,
            orders.c.order_no,
            orders.c.ns_internal_id.label("order_identity"),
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
