"""资料和通知操作前复核冻结依据，防止来源变化后继续发通知。"""

from backend.core.errors import ApiError
from backend.modules.review.public import current_bases

from ..dao import task_dao, task_line_dao

CHANGED = "采购来源或开票依据已变化/未核实，请重新审核后操作"
SUPERSEDED = "任务已被新审核版本替代"


def _changed(row, bases):
    basis = bases.get(row["purchase_line_id"])
    return not basis or not basis["source_current"] or basis["id"] != row["purchase_basis_id"]


def _ecommerce_reason(connection, task, *, lines=None, bases=None):
    if lines is None:
        lines = task_line_dao.by_tasks(connection, [task["id"]])
    if not lines:
        return CHANGED
    if bases is None:
        bases = current_bases(connection, [row["purchase_line_id"] for row in lines])
    for row in lines:
        if _changed(row, bases):
            return CHANGED
        basis = bases[row["purchase_line_id"]]
        refs = basis["source_refs"]
        if (
            not basis["allowed"]
            or basis["customs_approval_id"] != task["customs_approval_id"]
            or refs.get("source_scope") != task["source_scope"]
            or refs.get("logistics_declaration_id") != task["logistics_declaration_id"]
        ):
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
    bases = current_bases(connection, [row["purchase_line_id"] for row in lines])
    changed = {row["task_id"] for row in lines if _changed(row, bases)}
    grouped = {key: [] for key in ecommerce}
    for row in lines:
        if row["task_id"] in grouped:
            grouped[row["task_id"]].append(row)
    for key, own in grouped.items():
        if _ecommerce_reason(connection, tasks[key], lines=own, bases=bases):
            changed.add(key)
    return changed


def require_current(connection, task_id):
    """调用方须先锁定任务行：来源失效、审核换版的事件链也锁同一任务行，锁后复核在提交前不会过期。"""
    block = reason(connection, task_id)
    if block:
        raise ApiError(409, block)
