"""供应商主数据：按 NS 身份新增或更新名称。"""

from sqlalchemy import func, insert, or_, select, update

from backend.core.names import normalize_name

from ..entity import suppliers


def reference_id(connection, account, ns_internal_id):
    """只按同账套 NS 身份解析引用，保留现有名称与停用状态。"""
    return connection.execute(
        select(suppliers.c.id).where(
            suppliers.c.ns_account == account, suppliers.c.ns_internal_id == ns_internal_id
        )
    ).scalar_one_or_none()


def upsert(connection, account, party, now):
    row = (
        connection.execute(
            select(suppliers.c.id, suppliers.c.name)
            .where(suppliers.c.ns_account == account, suppliers.c.ns_internal_id == party["ns_internal_id"])
            .with_for_update()
        )
        .mappings()
        .first()
    )
    values = {
        "name": party["name"],
        "name_normalized": normalize_name(party["name"])[:255],
        "is_active": True,
    }
    if row is None:
        return connection.execute(
            insert(suppliers).values(
                ns_account=account,
                ns_internal_id=party["ns_internal_id"],
                created_at=now,
                updated_at=now,
                **values,
            )
        ).inserted_primary_key[0]
    if row["name"] != party["name"]:
        connection.execute(
            update(suppliers).where(suppliers.c.id == row["id"]).values(updated_at=now, **values)
        )
    return row["id"]


def names(connection, ids, business_line="trade"):
    """供应商名称与账套，按 ID 返回（含已停用，供历史任务展示）。"""
    if not ids:
        return {}
    lines = ("trade", "ecommerce") if business_line == "all" else (business_line,)
    query = select(suppliers.c.id, suppliers.c.name, suppliers.c.ns_account, suppliers.c.is_active).where(
        suppliers.c.id.in_(ids), suppliers.c.business_line.in_(lines)
    )
    return {
        row.id: {"name": row.name, "ns_account": row.ns_account or "", "active": bool(row.is_active)}
        for row in connection.execute(query)
    }


def ids_like(connection, keyword, limit):
    """名称包含关键字的供应商 ID（任务搜索用）。"""
    query = select(suppliers.c.id).where(suppliers.c.name.contains(keyword, autoescape=True)).limit(limit)
    return list(connection.execute(query).scalars())


def page(
    connection,
    account,
    keyword,
    offset,
    limit,
    *,
    include_ids=None,
    exclude_ids=(),
    matching_ids=(),
    name_terms=(),
    business_line="trade",
):
    """有效供应商分页（供应商群配置选择用）。"""
    lines = ("trade", "ecommerce") if business_line == "all" else (business_line,)
    conditions = [suppliers.c.is_active.is_(True), suppliers.c.business_line.in_(lines)]
    if account:
        conditions.append(suppliers.c.ns_account == account)
    if name_terms:
        conditions.append(or_(*(suppliers.c.name.contains(term, autoescape=True) for term in name_terms)))
    if keyword:
        conditions.append(
            or_(
                suppliers.c.name.contains(keyword, autoescape=True),
                suppliers.c.ns_internal_id.contains(keyword, autoescape=True),
                suppliers.c.id.in_(matching_ids),
            )
        )
    if include_ids is not None:
        conditions.append(suppliers.c.id.in_(include_ids))
    if exclude_ids:
        conditions.append(suppliers.c.id.not_in(exclude_ids))
    total = connection.execute(select(func.count()).select_from(suppliers).where(*conditions)).scalar()
    query = (
        select(
            suppliers.c.id,
            suppliers.c.ns_account,
            suppliers.c.name,
            suppliers.c.ns_internal_id,
            suppliers.c.revision,
            suppliers.c.business_line,
        )
        .where(*conditions)
        .order_by(suppliers.c.name, suppliers.c.id)
        .offset(offset)
        .limit(limit)
    )
    return total, [dict(row) for row in connection.execute(query).mappings()]


def manual_get(connection, supplier_id, business_line="ecommerce"):
    row = (
        connection.execute(
            select(suppliers)
            .where(
                suppliers.c.id == supplier_id,
                suppliers.c.business_line == business_line,
                suppliers.c.ns_account.is_(None),
                suppliers.c.ns_internal_id.is_(None),
            )
            .with_for_update()
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def line_ids(connection, business_line):
    return list(
        connection.execute(select(suppliers.c.id).where(suppliers.c.business_line == business_line)).scalars()
    )


def manual_named(connection, normalized, business_line="ecommerce"):
    row = (
        connection.execute(
            select(suppliers).where(
                suppliers.c.business_line == business_line, suppliers.c.name_normalized == normalized
            )
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def resolve_ecommerce(connection, name, now):
    """按规范化名称解析电商供应商主档；上游已明确提供供应商名，缺失时按名称建档。"""
    if not name:
        return None
    normalized = normalize_name(name)[:255]
    existing = manual_named(connection, normalized)
    if existing:
        return existing["id"]
    return connection.execute(
        insert(suppliers).values(
            business_line="ecommerce",
            ns_account=None,
            ns_internal_id=None,
            name=name[:255],
            name_normalized=normalized,
            revision=1,
            updated_by="",
            is_active=True,
            created_at=now,
            updated_at=now,
        )
    ).inserted_primary_key[0]


def save_manual(connection, supplier_id, name, normalized, actor, now, business_line="ecommerce"):
    values = {"name": name, "name_normalized": normalized, "updated_by": actor, "updated_at": now}
    if supplier_id is None:
        supplier_id = connection.execute(
            insert(suppliers).values(
                business_line=business_line,
                ns_account=None,
                ns_internal_id=None,
                revision=1,
                created_at=now,
                **values,
            )
        ).inserted_primary_key[0]
    else:
        connection.execute(
            update(suppliers)
            .where(
                suppliers.c.id == supplier_id,
                suppliers.c.business_line == business_line,
                suppliers.c.ns_account.is_(None),
                suppliers.c.ns_internal_id.is_(None),
            )
            .values(revision=suppliers.c.revision + 1, **values)
        )
    return manual_get(connection, supplier_id, business_line)
