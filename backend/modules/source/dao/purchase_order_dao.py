"""子采购单与子采购行。"""

from sqlalchemy import String, func, insert, literal, or_, select, update

from ..entity import (
    companies,
    customs_purchase_links,
    purchase_order_lines,
    purchase_orders,
    raw_records,
    sales_orders,
    suppliers,
)
from ..entity import (
    logistics_declarations as logistics,
)
from . import document_dao


def save(connection, account, document, now):
    return document_dao.save(
        connection,
        purchase_orders,
        purchase_order_lines,
        "purchase_order_id",
        account,
        document["ns_internal_id"],
        document["head"],
        document["lines"],
        now,
    )


def insert_ecommerce_order(connection, head, lines, now):
    """电商开票单元：独立于 NS 同步，不依赖 raw_records，直接插入子采购单与子采购行。"""
    order_id = connection.execute(
        insert(purchase_orders).values(**head, created_at=now, updated_at=now)
    ).inserted_primary_key[0]
    line_ids = []
    for line in lines:
        line_ids.append(
            connection.execute(
                insert(purchase_order_lines).values(
                    **line, purchase_order_id=order_id, created_at=now, updated_at=now
                )
            ).inserted_primary_key[0]
        )
    return order_id, line_ids


def replace_ecommerce_lines(connection, order_id, lines, now):
    """物流更正后按箱单行身份原地更新电商子采购行，返回各行 ID。

    行 ID 不变，开票依据按行换版、已收发票按行承接；来源中已移除的行停用保留，不物理删除。
    """
    existing = {
        row["source_line_key"]: dict(row)
        for row in connection.execute(
            select(purchase_order_lines)
            .where(purchase_order_lines.c.purchase_order_id == order_id)
            .with_for_update()
        ).mappings()
    }
    line_ids = []
    for line in lines:
        old = existing.pop(line["source_line_key"], None)
        if old:
            connection.execute(
                update(purchase_order_lines)
                .where(purchase_order_lines.c.id == old["id"])
                .values(**line, updated_at=now)
            )
            line_ids.append(old["id"])
        else:
            line_ids.append(
                connection.execute(
                    insert(purchase_order_lines).values(
                        **line, purchase_order_id=order_id, created_at=now, updated_at=now
                    )
                ).inserted_primary_key[0]
            )
    stale = [row["id"] for row in existing.values() if row["is_active"]]
    if stale:
        connection.execute(
            update(purchase_order_lines)
            .where(purchase_order_lines.c.id.in_(stale))
            .values(is_active=False, updated_at=now)
        )
    return line_ids


def ecommerce_orders(connection, logistics_declaration_id):
    """该物流来源已派生的电商子采购单；用于重复审核时避免重复建单。"""
    rows = connection.execute(
        select(purchase_orders).where(
            purchase_orders.c.logistics_declaration_id == logistics_declaration_id,
        )
    ).mappings()
    return {row["ns_internal_id"]: dict(row) for row in rows}


def ecommerce_heads(connection, order_ids):
    """电商子采购单连同物流来源（柜号、报关号、采购抬头）与供应商名称，供合同生成使用。"""
    if not order_ids:
        return []
    query = (
        select(
            purchase_orders.c.id,
            purchase_orders.c.ns_internal_id,
            purchase_orders.c.ns_account,
            purchase_orders.c.business_line,
            purchase_orders.c.order_no,
            purchase_orders.c.currency,
            purchase_orders.c.supplier_id,
            purchase_orders.c.company_id,
            purchase_orders.c.logistics_declaration_id,
            suppliers.c.name.label("supplier_name"),
            companies.c.name.label("company_name"),
            logistics.c.container_no,
            logistics.c.declaration_no,
            logistics.c.customs_title,
        )
        .select_from(
            purchase_orders.outerjoin(suppliers, suppliers.c.id == purchase_orders.c.supplier_id)
            .outerjoin(companies, companies.c.id == purchase_orders.c.company_id)
            .outerjoin(
                logistics,
                logistics.c.id == purchase_orders.c.logistics_declaration_id,
            )
        )
        .where(purchase_orders.c.id.in_(order_ids))
        .order_by(purchase_orders.c.id)
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def find_ids(connection, account, ns_ids):
    if not ns_ids:
        return {}
    rows = connection.execute(
        select(purchase_orders.c.ns_internal_id, purchase_orders.c.id).where(
            purchase_orders.c.ns_account == account, purchase_orders.c.ns_internal_id.in_(ns_ids)
        )
    )
    return {row.ns_internal_id: row.id for row in rows}


def orders(connection, ids, *, include_raw=True):
    """有效子采购单与名称，摘要读取可跳过原始数据连接。"""
    if not ids:
        return []
    source = purchase_orders.outerjoin(suppliers, suppliers.c.id == purchase_orders.c.supplier_id).outerjoin(
        companies, companies.c.id == purchase_orders.c.company_id
    )
    columns = [
        purchase_orders,
        suppliers.c.name.label("supplier_name"),
        suppliers.c.ns_internal_id.label("supplier_ns_id"),
        companies.c.name.label("company_name"),
        companies.c.ns_internal_id.label("company_ns_id"),
    ]
    if include_raw:
        source = source.outerjoin(raw_records, raw_records.c.id == purchase_orders.c.raw_record_id)
        columns.append(raw_records.c.payload.label("raw_payload"))
    query = (
        select(*columns)
        .select_from(source)
        .where(purchase_orders.c.id.in_(ids), purchase_orders.c.is_active.is_(True))
        .order_by(purchase_orders.c.order_no, purchase_orders.c.id)
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def lines(connection, order_ids):
    if not order_ids:
        return []
    query = (
        select(purchase_order_lines)
        .where(
            purchase_order_lines.c.purchase_order_id.in_(order_ids),
            purchase_order_lines.c.is_active.is_(True),
        )
        .order_by(purchase_order_lines.c.purchase_order_id, purchase_order_lines.c.id)
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def numbers(connection, ids):
    """子采购单号，按 ID 返回（含已停用，供历史任务展示）。"""
    if not ids:
        return {}
    query = select(purchase_orders.c.id, purchase_orders.c.order_no).where(purchase_orders.c.id.in_(ids))
    return {row.id: row.order_no for row in connection.execute(query)}


def ecommerce_container_orders(connection, container, *, order_ids=None):
    query = (
        select(purchase_orders.c.id)
        .join(logistics, logistics.c.id == purchase_orders.c.logistics_declaration_id)
        .where(
            purchase_orders.c.is_active.is_(True),
            purchase_orders.c.business_line == "ecommerce",
            logistics.c.is_active.is_(True),
            logistics.c.container_no == container,
        )
    )
    if order_ids is not None:
        query = query.where(purchase_orders.c.id.in_(order_ids))
    return ecommerce_heads(connection, list(connection.scalars(query)))


def with_declarations(connection, *, exact=None, within=None, order_ids=None):
    """有效子采购单及其有效关联报关单：exact 按单号精确查找；within 查找单号出现在该文本中的子采购单。

    返回 [{id, order_no, customs_declaration_id}]；单号含通配字符时再以 Python 精确核对，不按模糊结果直接采用。
    """
    declaration = (
        select(func.max(customs_purchase_links.c.customs_declaration_id))
        .where(
            customs_purchase_links.c.purchase_order_id == purchase_orders.c.id,
            customs_purchase_links.c.status == "active",
        )
        .scalar_subquery()
    )
    query = select(
        purchase_orders.c.id,
        purchase_orders.c.order_no,
        purchase_orders.c.business_line,
        purchase_orders.c.logistics_declaration_id,
        select(suppliers.c.name)
        .where(suppliers.c.id == purchase_orders.c.supplier_id)
        .scalar_subquery()
        .label("supplier_name"),
        declaration.label("customs_declaration_id"),
    ).where(purchase_orders.c.is_active.is_(True), purchase_orders.c.order_no.is_not(None))
    if order_ids is not None:
        query = query.where(purchase_orders.c.id.in_(order_ids))
    if exact is not None:
        query = query.where(purchase_orders.c.order_no == exact)
    else:
        query = query.where(
            func.length(purchase_orders.c.order_no) >= 3,
            literal(within, String).contains(purchase_orders.c.order_no),
        )
    rows = [dict(row) for row in connection.execute(query.order_by(purchase_orders.c.id)).mappings()]
    return rows if exact is not None else [row for row in rows if row["order_no"] in within]


def line_ids_by_supplier(connection, supplier_id=None, *, name_terms=()):
    """该供应商子采购单下的子采购行 ID（含已停用，供比对队列按供应商筛选）。"""
    query = select(purchase_order_lines.c.id).join(
        purchase_orders, purchase_orders.c.id == purchase_order_lines.c.purchase_order_id
    )
    if supplier_id is not None:
        query = query.where(purchase_orders.c.supplier_id == supplier_id)
    if name_terms:
        query = query.where(
            purchase_orders.c.supplier_id.in_(
                select(suppliers.c.id).where(
                    or_(*(suppliers.c.name.contains(term, autoescape=True) for term in name_terms))
                )
            )
        )
    return list(connection.execute(query).scalars())


def ids_like(connection, keyword, limit):
    """单号包含关键字的子采购单 ID（任务搜索用）。"""
    query = (
        select(purchase_orders.c.id)
        .where(purchase_orders.c.order_no.contains(keyword, autoescape=True))
        .limit(limit)
    )
    return list(connection.execute(query).scalars())


def line_names(connection, line_ids):
    """子采购行的品名与规格，按 ID 返回（含已停用）。"""
    if not line_ids:
        return {}
    query = select(
        purchase_order_lines.c.id,
        purchase_order_lines.c.item_name,
        purchase_order_lines.c.declaration_name,
        purchase_order_lines.c.specification,
    ).where(purchase_order_lines.c.id.in_(line_ids))
    return {row.id: dict(row._mapping) for row in connection.execute(query)}


def line_context(connection, line_ids, *, lock=False):
    """子采购行及所属子采购单、供应商、采购公司（发票比对用；含已停用记录，以便判断来源变化）。"""
    if not line_ids:
        return []
    query = (
        select(
            purchase_order_lines,
            purchase_orders.c.ns_account,
            purchase_orders.c.business_line,
            purchase_orders.c.logistics_declaration_id,
            logistics.c.customs_title,
            purchase_orders.c.supplier_id,
            purchase_orders.c.company_id,
            purchase_orders.c.parent_order_id,
            purchase_orders.c.parent_relation_status,
            purchase_orders.c.raw_record_id,
            purchase_orders.c.currency_raw_record_id,
            purchase_orders.c.order_no,
            purchase_orders.c.parent_order_no,
            sales_orders.c.order_no.label("sales_order_no"),
            purchase_orders.c.currency,
            purchase_orders.c.currency_source,
            purchase_orders.c.currency_issue,
            purchase_orders.c.is_active.label("order_active"),
            suppliers.c.name.label("supplier_name"),
            suppliers.c.name_normalized.label("supplier_name_normalized"),
            companies.c.name.label("company_name"),
            companies.c.name_normalized.label("company_name_normalized"),
        )
        .select_from(
            purchase_order_lines.join(
                purchase_orders, purchase_orders.c.id == purchase_order_lines.c.purchase_order_id
            )
            .outerjoin(logistics, logistics.c.id == purchase_orders.c.logistics_declaration_id)
            .outerjoin(suppliers, suppliers.c.id == purchase_orders.c.supplier_id)
            .outerjoin(companies, companies.c.id == purchase_orders.c.company_id)
            .outerjoin(
                sales_orders,
                (sales_orders.c.id == purchase_orders.c.sales_order_id)
                & (sales_orders.c.ns_account == purchase_orders.c.ns_account),
            )
        )
        .where(purchase_order_lines.c.id.in_(line_ids))
    )
    if lock:
        query = query.order_by(purchase_order_lines.c.id).with_for_update()
    return [dict(row) for row in connection.execute(query).mappings()]


def line_labels(connection, line_ids):
    """工作台只展示单号与供应商；同样保留停用记录，不计算比对摘要。"""
    if not line_ids:
        return {}
    query = (
        select(purchase_order_lines.c.id, purchase_orders.c.order_no, suppliers.c.name.label("supplier_name"))
        .select_from(
            purchase_order_lines.join(
                purchase_orders, purchase_orders.c.id == purchase_order_lines.c.purchase_order_id
            ).outerjoin(suppliers, suppliers.c.id == purchase_orders.c.supplier_id)
        )
        .where(purchase_order_lines.c.id.in_(line_ids))
    )
    return {row["id"]: dict(row) for row in connection.execute(query).mappings()}


def inherited_orders(connection, parent_id, values, now):
    ids = list(
        connection.execute(
            select(purchase_orders.c.id)
            .where(purchase_orders.c.parent_order_id == parent_id)
            .order_by(purchase_orders.c.id)
        ).scalars()
    )
    if ids:
        connection.execute(
            update(purchase_orders).where(purchase_orders.c.id.in_(ids)).values(**values, updated_at=now)
        )
    return ids


def all_line_ids(connection, order_ids):
    return (
        list(
            connection.execute(
                select(purchase_order_lines.c.id)
                .where(purchase_order_lines.c.purchase_order_id.in_(order_ids))
                .order_by(purchase_order_lines.c.id)
            ).scalars()
        )
        if order_ids
        else []
    )


def line_declarations(connection, line_ids):
    """{子采购行 ID: {order_no, customs_declaration_id}}：所属子采购单及其有效关联报关单（无关联为 None）。"""
    if not line_ids:
        return {}
    declaration = (
        select(func.max(customs_purchase_links.c.customs_declaration_id))
        .where(
            customs_purchase_links.c.purchase_order_id == purchase_orders.c.id,
            customs_purchase_links.c.status == "active",
        )
        .scalar_subquery()
    )
    query = (
        select(
            purchase_order_lines.c.id,
            purchase_orders.c.order_no,
            purchase_orders.c.id.label("order_id"),
            purchase_orders.c.business_line,
            purchase_orders.c.logistics_declaration_id,
            declaration.label("customs_declaration_id"),
        )
        .select_from(
            purchase_order_lines.join(
                purchase_orders, purchase_orders.c.id == purchase_order_lines.c.purchase_order_id
            )
        )
        .where(purchase_order_lines.c.id.in_(sorted(set(line_ids))))
    )
    return {row["id"]: dict(row) for row in connection.execute(query).mappings()}
