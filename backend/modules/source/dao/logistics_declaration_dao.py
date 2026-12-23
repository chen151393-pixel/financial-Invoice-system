"""物流来源及观察版本表访问，不访问同步表。"""

from sqlalchemy import func, insert, select, update

from ..entity.logistics_check import logistics_checks as checks
from ..entity.logistics_declaration import logistics_declarations as heads
from ..entity.logistics_declaration import logistics_versions as versions

# 审核、开票依据和通知只核对开票口径；沿用原字段名，调用方无需区分完整快照版本。
BASIS_IDENTITY = (
    heads.c.basis_version_id.label("version_id"),
    heads.c.basis_sha256.label("content_sha256"),
)


def page_heads(connection, scope, external_ids):
    query = (
        select(*(column for column in heads.c if column.name != "snapshot"))
        .where(heads.c.scope_key == scope, heads.c.external_id.in_(external_ids))
        .order_by(heads.c.id)
        .with_for_update()
    )
    return {row["external_id"]: row for row in connection.execute(query).mappings()}


def saved_snapshots(connection, ids):
    """只为内容有变化的资料读取原快照，用于判断开票字段是否变化。"""
    if not ids:
        return {}
    query = select(heads.c.id, heads.c.snapshot).where(heads.c.id.in_(ids))
    return dict(connection.execute(query).tuples().all())


def mark_seen(connection, ids, job_id):
    if ids:
        connection.execute(update(heads).where(heads.c.id.in_(ids)).values(last_job_id=job_id))


def record_check(connection, previous, job_id, kind, digest):
    connection.execute(
        insert(checks).values(
            declaration_id=previous["id"],
            job_id=job_id,
            kind=kind,
            version_id=previous["version_id"],
            content_sha256=digest,
            previous_no=previous["declaration_no"],
        )
    )


def create(connection, values):
    return connection.execute(insert(heads).values(**values)).inserted_primary_key[0]


def change(connection, head_id, values):
    connection.execute(update(heads).where(heads.c.id == head_id).values(**values))


def version(connection, values):
    connection.execute(insert(versions).values(**values))


def missing(connection, scope, job_id, container_no, protocol, start_date=None, end_date=None):
    query = select(
        heads.c.id,
        heads.c.version_id,
        heads.c.declaration_no,
        heads.c.content_sha256,
        heads.c.review_required,
    ).where(
        heads.c.scope_key == scope,
        heads.c.protocol == protocol,
        heads.c.is_active.is_(True),
        heads.c.last_job_id != job_id,
    )
    if container_no:
        query = query.where(heads.c.container_no == container_no)
    if start_date:
        loading_date = heads.c.snapshot["actualLoadingDate"].as_string()
        query = query.where(loading_date >= start_date, loading_date <= end_date)
    return connection.execute(query.order_by(heads.c.id).with_for_update()).mappings().all()


def legacy_evidence(connection, scope, protocol):
    return connection.execute(
        select(heads.c.id, heads.c.external_id, heads.c.revision, heads.c.content_sha256)
        .where(heads.c.scope_key == scope, heads.c.protocol == protocol)
        .order_by(heads.c.id)
    ).yield_per(500)


def legacy_exists(connection, scope, protocol):
    return (
        connection.execute(
            select(heads.c.id).where(heads.c.scope_key == scope, heads.c.protocol == protocol).limit(1)
        ).first()
        is not None
    )


def run_counts(connection, job_id):
    created = connection.execute(
        select(func.count())
        .select_from(versions)
        .where(versions.c.job_id == job_id, versions.c.revision == 1)
    ).scalar_one()
    changed = connection.execute(
        select(func.count())
        .select_from(versions)
        .where(versions.c.job_id == job_id, versions.c.revision > 1, versions.c.is_active.is_(True))
    ).scalar_one()
    disappeared = connection.execute(
        select(func.count())
        .select_from(versions)
        .where(versions.c.job_id == job_id, versions.c.is_active.is_(False))
    ).scalar_one()
    for kind, total in connection.execute(
        select(checks.c.kind, func.count()).where(checks.c.job_id == job_id).group_by(checks.c.kind)
    ):
        if kind == "missing":
            disappeared += total
        else:
            changed += total
    return {"created": created, "updated": changed, "missing": disappeared}


def listing(connection, scope, container_no, page, size):
    where = [heads.c.scope_key == scope]
    if container_no:
        where.append(heads.c.container_no == container_no)
    total = connection.execute(select(func.count()).select_from(heads).where(*where)).scalar_one()
    columns = [column for column in heads.c if column.name != "snapshot"]
    columns.extend(
        [
            heads.c.snapshot["versionNo"].as_integer().label("version_no"),
            heads.c.snapshot["confirmedAt"].as_string().label("confirmed_at"),
            heads.c.snapshot["publishedAt"].as_string().label("published_at"),
        ]
    )
    rows = (
        connection.execute(
            select(*columns).where(*where).order_by(heads.c.id.desc()).offset((page - 1) * size).limit(size)
        )
        .mappings()
        .all()
    )
    return rows, total


def ids_by_number(connection, number):
    query = select(heads.c.id).where(
        heads.c.is_active.is_(True), heads.c.declaration_no.contains(number, autoescape=True)
    )
    return list(connection.scalars(query))


def ids_by_container(connection, container_no):
    query = select(heads.c.id).where(
        heads.c.is_active.is_(True), heads.c.container_no.contains(container_no, autoescape=True)
    )
    return list(connection.scalars(query))


def ids_by_title(connection, title):
    query = select(heads.c.id).where(
        heads.c.is_active.is_(True), heads.c.customs_title.contains(title, autoescape=True)
    )
    return list(connection.scalars(query))


def basis_versions(connection, ids):
    """只取当前开票口径的版本和摘要，整单比对无需加载报关快照明细。"""
    query = select(
        heads.c.id,
        heads.c.scope_key,
        *BASIS_IDENTITY,
        heads.c.declaration_no,
        heads.c.container_no,
        heads.c.customs_title,
    ).where(heads.c.is_active.is_(True), heads.c.id.in_(ids))
    return {row["id"]: dict(row) for row in connection.execute(query).mappings()} if ids else {}


def snapshots_by_ids(connection, scope, head_ids):
    """按来源主键读取当前快照；只读当前有效资料，不读历史版本。

    电商报关比对需要明细行，明细只存在于快照 JSON 中，因此按主键取回后由 service 映射。
    """
    if not scope or not head_ids:
        return []
    query = select(
        heads.c.id,
        heads.c.container_no,
        heads.c.declaration_no,
        heads.c.customs_title,
        heads.c.external_id,
        *BASIS_IDENTITY,
        heads.c.snapshot,
    ).where(
        heads.c.scope_key == scope,
        heads.c.is_active.is_(True),
        heads.c.id.in_(head_ids),
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def heads_by_ids(connection, head_ids):
    """按来源主键读取当前有效资料（含 scope_key 与快照），供电商开票单元派生使用。"""
    if not head_ids:
        return []
    query = select(heads).where(heads.c.is_active.is_(True), heads.c.id.in_(head_ids))
    return [dict(row) for row in connection.execute(query).mappings()]


def detail(connection, scope, head_id):
    head = (
        connection.execute(select(heads).where(heads.c.scope_key == scope, heads.c.id == head_id))
        .mappings()
        .first()
    )
    history = (
        connection.execute(
            select(versions).where(versions.c.declaration_id == head_id).order_by(versions.c.revision.desc())
        )
        .mappings()
        .all()
        if head
        else []
    )
    observations = (
        connection.execute(
            select(checks).where(checks.c.declaration_id == head_id).order_by(checks.c.id.desc())
        )
        .mappings()
        .all()
        if head
        else []
    )
    return head, history, observations
