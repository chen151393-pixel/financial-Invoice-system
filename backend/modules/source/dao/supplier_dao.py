"""供应商主数据：按 NS 身份新增或更新名称。"""

from sqlalchemy import case, func, insert, or_, select, update

from backend.core.names import normalize_name

from ..entity import suppliers

profile_name = func.coalesce(suppliers.c.display_name, suppliers.c.name)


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


def _active_scope(account, business_line):
    lines = ("trade", "ecommerce") if business_line == "all" else (business_line,)
    conditions = [suppliers.c.is_active.is_(True), suppliers.c.business_line.in_(lines)]
    if account:
        conditions.append(suppliers.c.ns_account == account)
    return conditions


def active_counts(connection, account, business_line, scopes):
    counts = [func.count(case((suppliers.c.id.in_(ids), 1))).label(name) for name, ids in scopes.items()]
    query = (
        select(func.count().label("all"), *counts)
        .select_from(suppliers)
        .where(*_active_scope(account, business_line))
    )
    return dict(connection.execute(query).mappings().one())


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
    conditions = _active_scope(account, business_line)
    if name_terms:
        conditions.append(
            or_(
                *(suppliers.c.name.contains(term, autoescape=True) for term in name_terms),
                *(suppliers.c.display_name.contains(term, autoescape=True) for term in name_terms),
            )
        )
    if keyword:
        conditions.append(
            or_(
                suppliers.c.name.contains(keyword, autoescape=True),
                suppliers.c.display_name.contains(keyword, autoescape=True),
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
            profile_name.label("name"),
            suppliers.c.ns_internal_id,
            suppliers.c.revision,
            suppliers.c.business_line,
        )
        .where(*conditions)
        .order_by(profile_name, suppliers.c.id)
        .offset(offset)
        .limit(limit)
    )
    return total, [dict(row) for row in connection.execute(query).mappings()]


def editable(connection, supplier_id, business_line):
    row = (
        connection.execute(
            select(suppliers)
            .where(
                suppliers.c.id == supplier_id,
                suppliers.c.business_line == business_line,
                suppliers.c.is_active.is_(True),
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


def name_exists(connection, normalized, business_line, *, except_id=None):
    query = select(suppliers.c.id).where(
        suppliers.c.business_line == business_line,
        or_(suppliers.c.name_normalized == normalized, suppliers.c.display_name_normalized == normalized),
    )
    if except_id is not None:
        query = query.where(suppliers.c.id != except_id)
    return connection.scalar(query.limit(1)) is not None


def resolve_ecommerce(connection, name, now):
    """按规范化名称解析电商供应商主档；上游已明确提供供应商名，缺失时按名称建档。"""
    if not name:
        return None
    normalized = normalize_name(name)[:255]
    existing_id = connection.scalar(
        select(suppliers.c.id)
        .where(suppliers.c.business_line == "ecommerce", suppliers.c.name_normalized == normalized)
        .limit(1)
    )
    if existing_id is not None:
        return existing_id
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


def insert_manual(connection, name, normalized, actor, now, business_line):
    values = {"name": name, "name_normalized": normalized, "updated_by": actor, "updated_at": now}
    return connection.execute(
        insert(suppliers).values(business_line=business_line, revision=1, created_at=now, **values)
    ).inserted_primary_key[0]


def rename(connection, supplier, name, normalized, actor, now):
    values = {"updated_by": actor, "updated_at": now, "revision": supplier["revision"] + 1}
    if supplier["ns_account"] and supplier["ns_internal_id"]:
        # 档案名称独立于 NS 原名，避免改写已使用原名的开票依据和发票比对。
        values.update(
            display_name=name if name != supplier["name"] else None,
            display_name_normalized=normalized if name != supplier["name"] else None,
        )
    else:
        values.update(name=name, name_normalized=normalized)
    connection.execute(update(suppliers).where(suppliers.c.id == supplier["id"]).values(**values))
