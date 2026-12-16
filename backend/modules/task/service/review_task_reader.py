"""按冻结的开票依据读取实际任务，包含从其他报关单沿用的有效任务。"""

from collections import defaultdict

from ..dao import task_dao, task_line_dao
from .supplier_scope_reader import notify_for_suppliers


def review_task_outcomes(connection, lines, *, customs_approval_ids=None):
    if customs_approval_ids is not None:
        result = defaultdict(lambda: {"ids": [], "missing_basis": False})
        tasks = task_dao.by_customs_approvals(connection, customs_approval_ids)
        approvals = {task["id"]: task["customs_approval_id"] for task in tasks}
        for key, approval_id in approvals.items():
            result[approval_id]["ids"].append(key)
        for line in task_line_dao.by_tasks(connection, list(approvals)):
            if line["status"] != "superseded" and line["purchase_basis_id"] is None:
                result[approvals[line["task_id"]]]["missing_basis"] = True
        return result
    if not lines:
        return {}
    task_lines = task_line_dao.active_by_purchase_lines(
        connection, sorted({line["purchase_line_id"] for line in lines})
    )
    active_tasks = {
        task["id"]: task
        for task in task_dao.by_ids(connection, sorted({line["task_id"] for line in task_lines}))
        if task["status"] != "superseded"
    }
    by_basis = {
        (line["purchase_line_id"], line["purchase_basis_id"]): active_tasks[line["task_id"]]
        for line in task_lines
        if line["task_id"] in active_tasks
    }
    notified = notify_for_suppliers(connection, {line["supplier_id"] for line in lines})
    results = defaultdict(lambda: {"created": set(), "reused": set(), "muted": 0, "missing": 0})
    for line in lines:
        review_id = line["review_id"]
        result = results[review_id]
        task = by_basis.get((line["purchase_line_id"], line["purchase_basis_id"]))
        if task:
            result["created" if task["review_id"] == review_id else "reused"].add(task["id"])
        elif not notified[line["supplier_id"]]:
            result["muted"] += 1
        else:
            result["missing"] += 1
    return results
