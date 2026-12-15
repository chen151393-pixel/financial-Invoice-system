"""按冻结的开票依据读取实际任务，包含从其他报关单沿用的有效任务。"""

from collections import defaultdict

from backend.modules.source.public import ecommerce_contract_names, ecommerce_contract_rows

from ..dao import task_dao, task_line_dao
from .basis_guard import changed_task_ids
from .supplier_scope_reader import notify_for_suppliers


def review_contracts(connection, approval_id, declaration_id, scope, expected):
    """只返回有效审核下采购行集合完全相符的单任务合同，沿用任务详情的合同行。"""
    tasks = [
        task["id"]
        for task in task_dao.by_customs_approvals(connection, [approval_id])
        if task["logistics_declaration_id"] == declaration_id and task["source_scope"] == scope
    ]
    lines = task_line_dao.by_tasks(connection, tasks)
    if not lines:
        return {}
    changed = changed_task_ids(connection, lines)
    by_order = defaultdict(lambda: defaultdict(set))
    for line in lines:
        by_order[line["purchase_order_id"]][line["task_id"]].add(line["purchase_line_id"])
    owners = {
        order: task
        for order, candidates in by_order.items()
        for task, ids in candidates.items()
        if len(candidates) == 1 and task not in changed and ids == expected.get(order)
    }
    if not owners:
        return {}
    names = ecommerce_contract_names(connection, list(owners))
    rows = ecommerce_contract_rows(connection, list(owners))
    return {
        order: {"taskId": str(task), "filename": names[order], "items": rows[order]}
        for order, task in owners.items()
        if names.get(order) and rows.get(order)
    }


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
