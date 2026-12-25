"""开票任务：新增、加锁读取、状态更新与列表查询。"""

from sqlalchemy import case, desc, false, func, insert, or_, select, update

from ..entity import task_lines, tasks

SOURCE_ACCOUNT = func.coalesce(tasks.c.source_scope, tasks.c.ns_account)
GROUP_COLUMNS = {
    "supplier": tasks.c.supplier_id,
    "declaration": case(
        (tasks.c.business_line == "ecommerce", -tasks.c.logistics_declaration_id),
        else_=tasks.c.customs_declaration_id,
    ),
}
BOARD_COLUMNS = (
    tasks.c.id,
    tasks.c.business_line,
    tasks.c.ns_account,
    tasks.c.source_scope,
    tasks.c.logistics_declaration_id,
    tasks.c.customs_approval_id,
    tasks.c.supplier_id,
    tasks.c.company_id,
    tasks.c.currency,
    tasks.c.customs_declaration_id,
    tasks.c.status,
    tasks.c.created_at,
)


def insert_task(connection, values, now):
    return connection.execute(
        insert(tasks).values(created_at=now, updated_at=now, **values)
    ).inserted_primary_key[0]


def get(connection, task_id, *, lock=False):
    query = select(tasks).where(tasks.c.id == task_id)
    if lock:
        query = query.with_for_update()
    row = connection.execute(query).mappings().first()
    return dict(row) if row else None


def by_review(connection, review_id, *, lock=False):
    query = (
        select(tasks)
        .where(tasks.c.business_line == "trade", tasks.c.review_id == review_id)
        .order_by(tasks.c.id)
    )
    if lock:
        query = query.with_for_update()
    return [dict(row) for row in connection.execute(query).mappings()]


def current_ids_by_declaration(connection, declaration_id):
    """报关单下未被替代的任务 ID（资料到齐后据此重算完结）。"""
    query = select(tasks.c.id).where(
        tasks.c.business_line == "trade",
        tasks.c.customs_declaration_id == declaration_id,
        tasks.c.status != "superseded",
    )
    return sorted(connection.execute(query).scalars())


def ecommerce_archive_origins(connection, order_ids):
    query = (
        select(
            task_lines.c.purchase_order_id,
            tasks.c.customs_approval_id,
            tasks.c.logistics_declaration_id,
            tasks.c.source_scope,
        )
        .distinct()
        .join(tasks, task_lines.c.task_id == tasks.c.id)
        .where(
            task_lines.c.purchase_order_id.in_(order_ids),
            tasks.c.business_line == "ecommerce",
            tasks.c.status != "superseded",
        )
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def current_ids_by_orders(connection, order_ids):
    """含这些子采购单任务行的未被替代任务 ID。"""
    if not order_ids:
        return []
    query = (
        select(tasks.c.id)
        .distinct()
        .join(task_lines, task_lines.c.task_id == tasks.c.id)
        .where(task_lines.c.purchase_order_id.in_(order_ids), tasks.c.status != "superseded")
    )
    return sorted(connection.execute(query).scalars())


def current_by_orders(connection, order_ids):
    """{子采购单 ID: [未被替代的任务]}；回签按子采购单共享，撤销须核对全部关联任务。"""
    if not order_ids:
        return {}
    pairs = connection.execute(
        select(task_lines.c.purchase_order_id, task_lines.c.task_id)
        .distinct()
        .join(tasks, tasks.c.id == task_lines.c.task_id)
        .where(task_lines.c.purchase_order_id.in_(order_ids), tasks.c.status != "superseded")
    ).all()
    rows = {row["id"]: row for row in by_ids(connection, sorted({pair.task_id for pair in pairs}))}
    result = {}
    for order_id, task_id in sorted(map(tuple, pairs)):
        result.setdefault(order_id, []).append(rows[task_id])
    return result


def set_status(connection, task_id, status, now, *, completed_at=None):
    connection.execute(
        update(tasks)
        .where(tasks.c.id == task_id)
        .values(status=status, completed_at=completed_at, updated_at=now)
    )


def conditions(
    *,
    scope,
    account,
    keyword,
    supplier_ids,
    order_ids,
    supplier_id=None,
    declaration_ids=None,
    record_no="",
    trade_ids=None,
    logistics_ids=None,
    container_ids=None,
    company_ids=None,
    logistics_title_ids=None,
    matching_supplier_ids=None,
    matching_order_ids=None,
    business_line=None,
):
    """scope：current（未被替代）/ superseded / all；关键字匹配 CD 编号、供应商或子采购单；可按供应商筛选。

    declaration_ids：业务状态、报关单创建日期等条件预先算出的报关单 ID 集合；None 为不限，空集合无结果。
    """
    result = []
    if business_line is not None:
        # trade/ecommerce 按业务线过滤；all 不过滤（电商开票任务已接入）
        if business_line in ("trade", "ecommerce"):
            result.append(tasks.c.business_line == business_line)
    # 独立条件取交集；空匹配集合必须返回空结果，不能按未筛选处理。
    if record_no or trade_ids is not None or logistics_ids is not None:
        trade_matches = [tasks.c.customs_declaration_id.in_(trade_ids or ())]
        if record_no:
            trade_matches.append(tasks.c.record_no.contains(record_no, autoescape=True))
        result.append(
            or_(
                (tasks.c.business_line == "trade") & or_(*trade_matches),
                (tasks.c.business_line == "ecommerce")
                & tasks.c.logistics_declaration_id.in_(logistics_ids or ()),
            )
        )
    if container_ids is not None:
        result.extend(
            (tasks.c.business_line == "ecommerce", tasks.c.logistics_declaration_id.in_(container_ids))
        )
    if matching_supplier_ids is not None:
        result.append(tasks.c.supplier_id.in_(matching_supplier_ids))
    if company_ids is not None:
        result.append(
            or_(
                tasks.c.company_id.in_(company_ids),
                (tasks.c.business_line == "ecommerce")
                & tasks.c.company_id.is_(None)
                & tasks.c.logistics_declaration_id.in_(logistics_title_ids or ()),
            )
        )
    if matching_order_ids is not None:
        result.append(
            tasks.c.id.in_(
                select(task_lines.c.task_id).where(task_lines.c.purchase_order_id.in_(matching_order_ids))
            )
        )
    if declaration_ids is not None:
        result.append(
            tasks.c.customs_declaration_id.in_(sorted(declaration_ids)) if declaration_ids else false()
        )
    if supplier_id:
        result.append(tasks.c.supplier_id == supplier_id)
    if scope == "current":
        result.append(tasks.c.status != "superseded")
    elif scope == "superseded":
        result.append(tasks.c.status == "superseded")
    if account:
        result.append(SOURCE_ACCOUNT == account)
    if keyword:
        matches = [tasks.c.record_no.like(f"%{keyword}%")]
        if supplier_ids:
            matches.append(tasks.c.supplier_id.in_(supplier_ids))
        if order_ids:
            matches.append(
                tasks.c.id.in_(
                    select(task_lines.c.task_id).where(task_lines.c.purchase_order_id.in_(order_ids))
                )
            )
        result.append(or_(*matches))
    return result


def group_page(connection, where, group_by, offset, limit):
    """按分组分页：返回分组总数与本页分组键（最新任务在前）；供应商为空的任务归为一组。"""
    column = GROUP_COLUMNS[group_by]
    grouped = select(column.label("key"), func.max(tasks.c.id).label("latest")).where(*where).group_by(column)
    total = connection.execute(select(func.count()).select_from(grouped.subquery())).scalar()
    keys = connection.execute(grouped.order_by(desc("latest")).offset(offset).limit(limit)).scalars()
    return total, list(keys)


def in_groups(connection, where, group_by, keys):
    if not keys:
        return []
    column = GROUP_COLUMNS[group_by]
    known = [key for key in keys if key is not None]
    matches = [column.in_(known)] if known else []
    if None in keys:
        matches.append(column.is_(None))
    query = select(tasks).where(*where, or_(*matches)).order_by(tasks.c.id.desc())
    return [dict(row) for row in connection.execute(query).mappings()]


def by_statuses(
    connection, where, statuses, *, offset=None, limit=None, newest_first=False, heads_only=False
):
    """符合条件且处于给定状态的任务；采购任务台默认等待最久（编号最小）的在前。"""
    order = tasks.c.id.desc() if newest_first else tasks.c.id
    query = (
        select(*(BOARD_COLUMNS if heads_only else (tasks,)))
        .where(*where, tasks.c.status.in_(statuses))
        .order_by(order)
    )
    if limit is not None:
        query = query.offset(offset or 0).limit(limit)
    return [dict(row) for row in connection.execute(query).mappings()]


def status_counts(connection, where):
    query = select(tasks.c.status, func.count()).where(*where).group_by(tasks.c.status)
    return {status: count for status, count in connection.execute(query)}


def declaration_statuses(connection, account):
    """{报关单 ID: [当前任务状态]}，供按业务状态（报关单下最慢的阶段）筛选。"""
    query = select(tasks.c.customs_declaration_id, tasks.c.status).where(
        tasks.c.business_line == "trade", tasks.c.status != "superseded"
    )
    if account:
        query = query.where(tasks.c.ns_account == account)
    result = {}
    for row in connection.execute(query):
        result.setdefault(row.customs_declaration_id, []).append(row.status)
    return result


def supplier_ids(connection, account, *, business_line=None):
    """未被替代的任务涉及的供应商，供筛选下拉使用。"""
    query = (
        select(tasks.c.supplier_id)
        .distinct()
        .where(tasks.c.status != "superseded", tasks.c.supplier_id.is_not(None))
    )
    if account:
        query = query.where(tasks.c.ns_account == account)
    if business_line is not None:
        if business_line in ("trade", "ecommerce"):
            query = query.where(tasks.c.business_line == business_line)
    return list(connection.execute(query).scalars())


def accounts(connection, business_line=None):
    query = select(SOURCE_ACCOUNT).distinct().order_by(SOURCE_ACCOUNT)
    if business_line:
        query = query.where(tasks.c.business_line == business_line)
    return list(connection.execute(query).scalars())


def by_ids(connection, task_ids, *, lock=False):
    if not task_ids:
        return []
    query = select(tasks).where(tasks.c.id.in_(task_ids)).order_by(tasks.c.id)
    if lock:
        query = query.with_for_update()
    return [dict(row) for row in connection.execute(query).mappings()]


def by_customs_approvals(connection, approval_ids):
    if not approval_ids:
        return []
    query = select(tasks).where(
        tasks.c.business_line == "ecommerce",
        tasks.c.customs_approval_id.in_(approval_ids),
        tasks.c.status != "superseded",
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def open_lines(connection, purchase_line_ids):
    """有效任务行及所属任务字段；purchase_line_ids 为 None 时返回全部未结束（open / partial）的行。"""
    query = select(
        task_lines.c.id.label("task_line_id"),
        task_lines.c.task_id,
        task_lines.c.purchase_order_id,
        task_lines.c.purchase_line_id,
        task_lines.c.purchase_basis_id,
        task_lines.c.requires_review,
        task_lines.c.ledger_sha256,
        task_lines.c.pending_quantity,
        task_lines.c.pending_amount,
        task_lines.c.expected_quantity,
        task_lines.c.unit,
        task_lines.c.expected_amount,
        task_lines.c.received_quantity,
        task_lines.c.received_amount,
        task_lines.c.status,
        tasks.c.status.label("task_status"),
        tasks.c.ns_account,
        tasks.c.record_no,
        tasks.c.customs_declaration_id,
        tasks.c.supplier_id,
        tasks.c.company_id,
        tasks.c.currency,
    ).select_from(task_lines.join(tasks, tasks.c.id == task_lines.c.task_id))
    if purchase_line_ids is None:
        query = query.where(task_lines.c.status.in_(("open", "partial")))
    else:
        query = query.where(task_lines.c.active_purchase_line_id.in_(purchase_line_ids))
    return [dict(row) for row in connection.execute(query.order_by(task_lines.c.id)).mappings()]
