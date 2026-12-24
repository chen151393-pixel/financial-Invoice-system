"""按详情的办理口径复核上传范围，后台批次只重读已核实的原成员。"""

from dataclasses import dataclass

from backend.core.errors import ApiError

from ..dao import supplier_task_dao, task_dao, task_line_dao
from ..dto.upload_scope_dto import TaskUploadScope
from . import basis_guard

STALE = "任务范围已变化，请刷新详情后重新上传"


@dataclass(frozen=True)
class UploadTargets:
    request: TaskUploadScope
    line: str
    orders: dict[int, int]
    lines: dict[int, int]

    def contains(self, order_id, order):
        key = "logistics_declaration_id" if self.line == "ecommerce" else "customs_declaration_id"
        return (
            order_id in self.orders
            and order["business_line"] == self.line
            and order[key] == self.orders[order_id]
        )


def upload_targets(connection, scope, line, *, queued=False, lock=False):
    anchor_id = int(scope.taskId)
    anchor = task_dao.get(connection, anchor_id)
    if not anchor or (line and anchor["business_line"] != line):
        raise ApiError(403, "任务不存在或不属于当前业务端")
    if anchor["status"] == "superseded":
        raise ApiError(409, basis_guard.SUPERSEDED)
    line = anchor["business_line"]
    ids = sorted(map(int, scope.memberIds or [scope.taskId]))
    if scope.memberIds and not queued:
        rows = supplier_task_dao.by_anchor(connection, anchor_id, completed=scope.completed, lock=lock)
    else:
        # 同批前一份回签可能令任务完结；不可因此把后来加入的同供应商任务带入队列。
        rows = task_dao.by_ids(connection, ids, lock=lock)
    if [r["id"] for r in rows] != ids or any(
        r["status"] == "superseded" or supplier_task_dao.identity(r) != supplier_task_dao.identity(anchor)
        for r in rows
    ):
        raise ApiError(409, STALE)
    items = task_line_dao.by_tasks(connection, ids)
    changed = basis_guard.changed_task_ids(connection, items)
    key = "logistics_declaration_id" if line == "ecommerce" else "customs_declaration_id"
    declarations = {r["id"]: r[key] for r in rows}
    orders, lines = {}, {}
    for item in items:
        if item["task_id"] in changed or item["status"] == "superseded":
            continue
        order_id = item["purchase_order_id"]
        declaration = declarations[item["task_id"]]
        if not declaration or orders.setdefault(order_id, declaration) != declaration:
            raise ApiError(409, STALE)
        lines[item["purchase_line_id"]] = order_id
    if not lines:
        raise ApiError(409, basis_guard.CHANGED if changed else STALE)
    return UploadTargets(scope, line, orders, lines)
