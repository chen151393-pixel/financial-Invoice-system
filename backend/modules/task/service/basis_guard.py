"""资料和通知操作前复核冻结依据，防止来源变化后继续发通知。"""

from backend.core.errors import ApiError
from backend.modules.review.public import current_bases, ecommerce_approvals_current
from backend.modules.source.public import logistics_declarations_by_ids

from ..dao import task_dao, task_line_dao

CHANGED = "采购来源或开票依据已变化/未核实，请重新审核后操作"
SUPERSEDED = "任务已被新审核版本替代"


def _changed(row, bases):
    basis = bases.get(row["purchase_line_id"])
    return not basis or not basis["source_current"] or basis["id"] != row["purchase_basis_id"]


def _ecommerce_reason(connection, task):
    """电商没有财务审核与采购依据：依据即海关审核记录与物流来源摘要是否仍为当前版本。"""
    approval = ecommerce_approvals_current(connection, [task["customs_approval_id"]]).get(
        task["customs_approval_id"]
    )
    if not approval or approval["declaration_id"] != task["logistics_declaration_id"]:
        return CHANGED
    source = logistics_declarations_by_ids(
        connection, [task["logistics_declaration_id"]], logistics_scope=task["source_scope"]
    ).get(task["logistics_declaration_id"])
    if not source or source["contentSha256"] != (approval["source_sha256"] or ""):
        return CHANGED
    if not task_line_dao.by_tasks(connection, [task["id"]]):
        return CHANGED
    return ""


def reason(connection, task_id):
    task = task_dao.get(connection, task_id)
    if task and task["status"] == "superseded":
        return SUPERSEDED
    if task and task["business_line"] == "ecommerce":
        return _ecommerce_reason(connection, task)
    lines = task_line_dao.by_tasks(connection, [task_id])
    bases = current_bases(connection, [row["purchase_line_id"] for row in lines])
    return CHANGED if any(_changed(row, bases) for row in lines) else ""


def changed_task_ids(connection, lines):
    """批量版本：lines 为未被替代任务的任务行，返回来源或依据已变化的任务 ID 集合（只读展示用）。"""
    task_ids = sorted({row["task_id"] for row in lines})
    tasks = {row["id"]: row for row in task_dao.by_ids(connection, task_ids)}
    ecommerce = {task_id for task_id, task in tasks.items() if task["business_line"] == "ecommerce"}
    trade_lines = [row for row in lines if row["task_id"] not in ecommerce]
    bases = current_bases(connection, [row["purchase_line_id"] for row in trade_lines])
    changed = {row["task_id"] for row in trade_lines if _changed(row, bases)}
    changed.update(task_id for task_id in ecommerce if _ecommerce_reason(connection, tasks[task_id]))
    return changed


def require_current(connection, task_id):
    """调用方须先锁定任务行：来源失效、审核换版的事件链也锁同一任务行，锁后复核在提交前不会过期。"""
    block = reason(connection, task_id)
    if block:
        raise ApiError(409, block)
