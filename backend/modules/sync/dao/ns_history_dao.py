"""合并当前身份手动分页、当前账套计划批次（可选再合并柠檬云发票批次），在数据库中排序、筛选和分页。"""

from sqlalchemy import JSON, case, func, literal, select, type_coerce, union_all

from ..entity.logistics_job import logistics_jobs
from ..entity.ns_run import ns_runs
from ..entity.sync_run import sync_runs


def _manual_columns():
    result = ns_runs.c.result
    storage = result["storage"]
    counts = result["batch"]["counts"]

    def amount(value):
        return func.coalesce(value.as_integer(), 0)

    def storage_counts(section):
        return func.json_object(
            "created", amount(storage[section]["created"]), "updated", amount(storage[section]["updated"])
        )

    # 列表汇总和详情共用原模型，库内只取实际需要的结果标量。
    projected = func.json_object(
        "message",
        result["message"].as_string(),
        "count",
        amount(result["count"]),
        "storage",
        func.json_object("customs", storage_counts("customs"), "purchase", storage_counts("purchase")),
        "batch",
        func.json_object(
            "counts",
            func.json_object("failed", amount(counts["failed"]), "skipped", amount(counts["skipped"])),
        ),
    )
    return [
        ns_runs.c.id,
        ns_runs.c.request_id,
        ns_runs.c.kind,
        ns_runs.c.status,
        ns_runs.c.request,
        ns_runs.c.error,
        ns_runs.c.created_at,
        ns_runs.c.updated_at,
        type_coerce(projected, JSON).label("result"),
    ]


def list_page(
    connection,
    scope,
    manual_scope,
    executing,
    page,
    size,
    phase=None,
    *,
    lemon_scope=None,
    logistics_scope=None,
    source=None,
):
    """返回 ([(记录类型, 行)], 总数, 各状态计数)；记录类型为 plan、manual、lemon、logistics。

    四类记录统一按执行时间（批次开始时间、手动分页提交时间、物流作业创建时间）倒序。
    source 指定时只取该来源；未传对应 scope 时该来源不参与，与原 NS 列表一致。
    """
    # 展示状态由 service 提供执行集合；进程遗留 running 不再计为执行中。
    manual_phase = case(
        (ns_runs.c.status == "interrupted", "unknown"),
        ((ns_runs.c.status == "running") & ns_runs.c.request_id.not_in(executing), "unknown"),
        else_=ns_runs.c.status,
    )
    parts = []
    if source in (None, "ns"):
        parts += [
            select(
                sync_runs.c.id,
                literal("plan").label("record_type"),
                sync_runs.c.phase,
                sync_runs.c.started_at.label("started_at"),
            ).where(sync_runs.c.scope_key == scope),
            select(ns_runs.c.id, literal("manual"), manual_phase, ns_runs.c.created_at).where(
                ns_runs.c.scope_key == manual_scope, ns_runs.c.run_id.is_(None)
            ),
        ]
    if lemon_scope is not None and source in (None, "lemon"):
        parts.append(
            # 单独查询柠檬云时它是唯一子查询，列名须自带标签
            select(
                sync_runs.c.id,
                literal("lemon").label("record_type"),
                sync_runs.c.phase,
                sync_runs.c.started_at.label("started_at"),
            ).where(sync_runs.c.scope_key == lemon_scope)
        )
    if logistics_scope is not None and source in (None, "logistics"):
        parts.append(
            # 物流作业在独立表，按创建时间参与同一时间线
            select(
                logistics_jobs.c.id,
                literal("logistics").label("record_type"),
                logistics_jobs.c.phase,
                logistics_jobs.c.created_at.label("started_at"),
            ).where(logistics_jobs.c.scope_key == logistics_scope)
        )
    if not parts:
        return [], 0, {}
    records = (union_all(*parts) if len(parts) > 1 else parts[0]).subquery()
    counts = dict(connection.execute(select(records.c.phase, func.count()).group_by(records.c.phase)).all())
    filtered = select(records)
    if phase:
        filtered = filtered.where(records.c.phase == phase)
    total = counts.get(phase, 0) if phase else sum(counts.values())
    selected = (
        connection.execute(
            filtered.order_by(records.c.started_at.desc(), records.c.record_type, records.c.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        .mappings()
        .all()
    )
    details = {}
    for record_type, table in (
        ("plan", sync_runs),
        ("manual", ns_runs),
        ("lemon", sync_runs),
        ("logistics", logistics_jobs),
    ):
        ids = [row["id"] for row in selected if row["record_type"] == record_type]
        if ids:
            columns = _manual_columns() if record_type == "manual" else [table]
            for row in connection.execute(select(*columns).where(table.c.id.in_(ids))).mappings():
                details[record_type, row["id"]] = dict(row)
    return [(row["record_type"], details[row["record_type"], row["id"]]) for row in selected], total, counts
