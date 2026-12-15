"""海关来源归属查询；只读 source 表，不合并不同系统或环境的资料身份。"""

from sqlalchemy import or_, select

from ..entity.logistics_check import logistics_checks
from ..entity.logistics_declaration import logistics_declarations, logistics_versions


def logistics_by_numbers(connection, numbers, scope):
    if not scope or not numbers:
        return []
    query = select(
        logistics_declarations.c.id,
        logistics_declarations.c.declaration_no,
        logistics_declarations.c.external_id,
        logistics_declarations.c.customs_title,
        logistics_declarations.c.version_id,
        logistics_declarations.c.protocol,
    ).where(
        logistics_declarations.c.scope_key == scope,
        logistics_declarations.c.is_active.is_(True),
        logistics_declarations.c.declaration_no.in_(numbers),
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def logistics_job_numbers(connection, scope, job_id):
    changed_ids = select(logistics_versions.c.declaration_id).where(logistics_versions.c.job_id == job_id)
    checked_ids = select(logistics_checks.c.declaration_id).where(logistics_checks.c.job_id == job_id)
    affected = select(logistics_declarations.c.id).where(
        logistics_declarations.c.scope_key == scope,
        or_(
            logistics_declarations.c.last_job_id == job_id,
            logistics_declarations.c.id.in_(changed_ids.union_all(checked_ids)),
        ),
    )
    current = select(logistics_declarations.c.declaration_no).where(logistics_declarations.c.id.in_(affected))
    # 报关号更正时旧号也须重匹配；只取号码，不读取历史完整快照。
    historical = select(logistics_versions.c.snapshot["declarationNo"].as_string()).where(
        logistics_versions.c.declaration_id.in_(affected)
    )
    previous = select(logistics_checks.c.previous_no).where(
        logistics_checks.c.job_id == job_id, logistics_checks.c.declaration_id.in_(affected)
    )
    return sorted(
        {number for number in connection.execute(current.union(historical, previous)).scalars() if number}
    )
