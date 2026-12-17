"""财务查询快照：仅操作 review 表，在数据库筛选、聚合和分页。"""

from sqlalchemy import and_, case, delete, func, insert, or_, select

from ..entity.calculation_job import calculation_jobs as jobs
from ..entity.declaration_snapshot import declaration_snapshots as snapshots
from ..entity.snapshot_supplier import snapshot_suppliers as suppliers
from .snapshot_search import conditions as search_conditions
from .snapshot_search import margin_status_matches


def approval_payloads(connection, declaration_ids):
    if not declaration_ids:
        return {}
    query = select(
        snapshots.c.customs_declaration_id, func.json_extract(snapshots.c.payload, "$.review")
    ).where(snapshots.c.customs_declaration_id.in_(declaration_ids))
    return dict(connection.execute(query).all())


def replace_account(connection, account, rows, supplier_rows):
    # 只替换可重建的查询投影，审核记录、冻结依据和来源数据保持不变。
    connection.execute(delete(suppliers).where(suppliers.c.ns_account == account))
    connection.execute(delete(snapshots).where(snapshots.c.ns_account == account))
    for start in range(0, len(rows), 100):
        connection.execute(insert(snapshots), rows[start : start + 100])
    for start in range(0, len(supplier_rows), 300):
        connection.execute(insert(suppliers), supplier_rows[start : start + 300])


def _fresh(key):
    return and_(jobs.c.requested_revision == jobs.c.completed_revision, jobs.c.calculation_key == key)


def detail_rows(connection, ids, key):
    if connection.dialect.name == "sqlite":
        # MySQL 的无符号主键可以超过 SQLite 的整数范围；本地库不会有这样的记录。
        ids = [identity for identity in ids if identity <= 2**63 - 1]
    if not ids:
        return []
    query = (
        select(snapshots.c.payload, snapshots.c.calculated_at, _fresh(key).label("fresh"), jobs.c.last_error)
        .join(jobs, jobs.c.ns_account == snapshots.c.ns_account)
        .where(snapshots.c.customs_declaration_id.in_(ids))
    )
    return connection.execute(query).mappings().all()


def _summary_page(page_query, dialect):
    # 排序分页只搬运主键和单头字段，再回表生成当前页摘要。
    page = page_query.with_only_columns(
        snapshots.c.id,
        snapshots.c.declaration_date,
        snapshots.c.customs_declaration_id,
        page_query.selected_columns.calculated_at,
        page_query.selected_columns.fresh,
        page_query.selected_columns.last_error,
    ).subquery()
    payload = func.json_set(
        snapshots.c.payload, "$.customsLines", func.json_array(), "$.unlinkedLines", func.json_array()
    )
    return (
        select(
            payload.label("payload"),
            page.c.calculated_at,
            page.c.fresh,
            page.c.last_error,
            func.coalesce(
                snapshots.c.margin_negative, margin_status_matches("negative", dialect), False
            ).label("margin_alert"),
            func.coalesce(
                snapshots.c.unit_mismatch, margin_status_matches("unit_mismatch", dialect), False
            ).label("unit_mismatch"),
            margin_status_matches("quantity_mismatch", dialect).label("quantity_mismatch"),
        )
        .select_from(page.join(snapshots, snapshots.c.id == page.c.id))
        .order_by(page.c.declaration_date.desc(), page.c.customs_declaration_id.desc())
    )


def browse(connection, query, key, month_start, month_end, declaration_ids=None, *, customs_approved_ids=()):
    fresh = _fresh(key)
    pending = snapshots.c.review_status == "pending"
    approved = snapshots.c.review_status == "approved"
    approved_this_month = and_(
        approved, snapshots.c.approved_at >= month_start, snapshots.c.approved_at < month_end
    )
    customs_approved = snapshots.c.customs_declaration_id.in_(customs_approved_ids)
    current_pending = and_(pending, fresh)
    alert = and_(current_pending, snapshots.c.margin_negative.is_(True))
    unit_alert = and_(current_pending, snapshots.c.unit_mismatch.is_(True))
    legacy = and_(
        current_pending, or_(snapshots.c.margin_negative.is_(None), snapshots.c.unit_mismatch.is_(None))
    )
    auto = and_(pending, fresh, snapshots.c.auto_eligible.is_(True))
    conditions = search_conditions(query, connection.dialect.name)
    if declaration_ids is not None:
        conditions.append(snapshots.c.customs_declaration_id.in_(declaration_ids))
    if query.account:
        conditions.append(snapshots.c.ns_account == query.account)
    if query.keyword:
        conditions.append(snapshots.c.search_text.contains(query.keyword, autoescape=True))
    if query.supplierId:
        conditions.append(
            snapshots.c.customs_declaration_id.in_(
                select(suppliers.c.declaration_id).where(suppliers.c.supplier_id == int(query.supplierId))
            )
        )
    joined = snapshots.join(jobs, jobs.c.ns_account == snapshots.c.ns_account)
    aggregate = {"all": func.count()}
    for name, condition in {
        "pending": pending,
        "approved": approved,
        "customsApproved": customs_approved,
        "changed": and_(pending, snapshots.c.source_changed.is_(True)),
        "approvedThisMonth": approved_this_month,
        "marginAlert": alert,
        "unitMismatch": unit_alert,
        "autoApprovable": auto,
        "legacy": legacy,
    }.items():
        aggregate[name] = func.coalesce(func.sum(case((condition, 1), else_=0)), 0)
    counts = dict(
        connection.execute(
            select(*[expression.label(name) for name, expression in aggregate.items()])
            .select_from(joined)
            .where(*conditions)
        )
        .mappings()
        .one()
    )
    # MySQL SUM(CASE...) 返回 Decimal；这里是计数，不是金额，统一转为接口整数。
    counts = {name: int(value) for name, value in counts.items()}
    if counts.pop("legacy"):
        # 常规聚合与分页均不解析异常 JSON。只为尚未写入标记的快照补齐缺失的计数。
        old_alert = and_(
            snapshots.c.margin_negative.is_(None),
            margin_status_matches("negative", connection.dialect.name),
        )
        old_unit_alert = and_(
            snapshots.c.unit_mismatch.is_(None),
            margin_status_matches("unit_mismatch", connection.dialect.name),
        )
        count_alert, count_unit = connection.execute(
            select(
                func.count(case((old_alert, 1))),
                func.count(case((old_unit_alert, 1))),
            )
            .select_from(joined)
            .where(*conditions, legacy)
        ).one()
        counts["marginAlert"] += count_alert
        counts["unitMismatch"] += count_unit
        alert = or_(alert, and_(current_pending, old_alert))
        unit_alert = or_(unit_alert, and_(current_pending, old_unit_alert))
    selected = {
        "approved_this_month": approved_this_month,
        "pending": pending,
        "approved": approved,
        "customs_approved": customs_approved,
        "margin_alert": alert,
        "unit_mismatch": unit_alert,
        "auto": auto,
    }
    if query.status in selected:
        conditions.append(selected[query.status])
    count_key = {
        "approved_this_month": "approvedThisMonth",
        "margin_alert": "marginAlert",
        "unit_mismatch": "unitMismatch",
        "auto": "autoApprovable",
        "customs_approved": "customsApproved",
    }
    total = counts[count_key.get(query.status, query.status)]
    page_query = (
        select(snapshots.c.payload, snapshots.c.calculated_at, fresh.label("fresh"), jobs.c.last_error)
        .select_from(joined)
        .where(*conditions)
        .order_by(snapshots.c.declaration_date.desc(), snapshots.c.customs_declaration_id.desc())
        .limit(query.pageSize)
        .offset((query.page - 1) * query.pageSize)
    )
    if not query.includeDetails:
        page_query = _summary_page(page_query, connection.dialect.name)
    page = list(connection.execute(page_query).mappings())
    supplier_query = select(suppliers.c.supplier_id, suppliers.c.name).distinct()
    if query.account:
        supplier_query = supplier_query.where(suppliers.c.ns_account == query.account)
    options = list(
        connection.execute(supplier_query.order_by(suppliers.c.name, suppliers.c.supplier_id)).mappings()
    )
    job_rows = list(connection.execute(select(jobs).order_by(jobs.c.ns_account)).mappings())
    return counts, total, page, options, job_rows
