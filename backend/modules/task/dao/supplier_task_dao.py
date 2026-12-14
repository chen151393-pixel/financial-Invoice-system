"""供应商办理范围：只读本模块任务表，不按名称合并身份。"""

from sqlalchemy import or_, select, tuple_

from ..entity import tasks
from .task_dao import BOARD_COLUMNS, SOURCE_ACCOUNT


def identity(row):
    account = row.get("source_scope") if row["business_line"] == "ecommerce" else row["ns_account"]
    if account and row["supplier_id"] and row["currency"]:
        if row["company_id"]:
            return (row["business_line"], account, row["supplier_id"], row["company_id"], row["currency"])
        if row["business_line"] == "ecommerce" and row["logistics_declaration_id"]:
            # 旧电商任务缺公司 ID，按同一物流报关来源确认采购抬头范围。
            return ("legacy", account, row["supplier_id"], row["logistics_declaration_id"], row["currency"])
    return ("task", row["id"])


def expand(
    connection, rows, *, completed=False, all_statuses=False, lock=False, heads_only=False, logistics_id=None
):
    if not rows:
        return []
    keys = {identity(row) for row in rows}
    normal = [key for key in keys if key[0] in ("trade", "ecommerce")]
    legacy = [key[1:] for key in keys if key[0] == "legacy"]
    isolated = [key[1] for key in keys if len(key) == 2]
    clauses = []
    if normal:
        clauses.append(
            tuple_(
                tasks.c.business_line,
                SOURCE_ACCOUNT,
                tasks.c.supplier_id,
                tasks.c.company_id,
                tasks.c.currency,
            ).in_(normal)
        )
    if isolated:
        clauses.append(tasks.c.id.in_(isolated))
    if legacy:
        clauses.append(
            (tasks.c.business_line == "ecommerce")
            & tasks.c.company_id.is_(None)
            & tuple_(
                tasks.c.source_scope, tasks.c.supplier_id, tasks.c.logistics_declaration_id, tasks.c.currency
            ).in_(legacy)
        )
    query = select(*(BOARD_COLUMNS if heads_only else (tasks,))).where(or_(*clauses)).order_by(tasks.c.id)
    if logistics_id is not None:
        query = query.where(tasks.c.logistics_declaration_id == logistics_id)
    if not all_statuses:
        query = query.where(
            tasks.c.status == "completed" if completed else tasks.c.status.not_in(("completed", "superseded"))
        )
    if lock:
        query = query.with_for_update()
    return [dict(row) for row in connection.execute(query).mappings()]


def by_anchor(connection, task_id, *, completed=False, lock=False):
    row = connection.execute(select(tasks).where(tasks.c.id == task_id)).mappings().first()
    if not row:
        return []
    active = expand(connection, [dict(row)], completed=completed, lock=lock)
    if active or completed:
        return active
    return expand(connection, [dict(row)], completed=True, lock=lock)
