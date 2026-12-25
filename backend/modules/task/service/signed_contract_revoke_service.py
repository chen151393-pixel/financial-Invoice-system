"""按当前回签版本撤销登记。原件可能已经由用户移走，撤销不依赖共享盘。"""

from datetime import datetime, timezone

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.write_lock import transaction

from ..dao import event_dao, signed_contract_dao, task_dao, task_line_dao
from ..policy.document_policy import linked_revoke_block, revoke_block
from ..vo.signed_contract_vo import SignedRevokeResult
from . import basis_guard
from .progress_service import refresh_tasks

EVENT = "signed_contract_revoked"
STALE = "回签合同已撤销或已换版，请刷新后核实"


class SignedContractRevokeService:
    def __init__(self, engine):
        self.engine = engine

    def revoke(self, task_id, order_id, body, actor, *, line):
        if actor.startswith("service:"):
            raise ApiError(403, "服务身份只读，不能撤销回签合同")
        try:
            with transaction(self.engine, "task") as connection:
                self._revoke(connection, task_id, order_id, body, actor, line)
        except SQLAlchemyError:
            raise ApiError(503, "撤销结果未能确认，请刷新后核实，重试须沿用请求编号") from None
        return SignedRevokeResult(contractId=body.contractId, message="已撤销回签登记，共享盘文件未改动。")

    def _revoke(self, connection, task_id, order_id, body, actor, line):
        anchor = task_dao.get(connection, task_id)
        if not anchor or (line is not None and anchor["business_line"] != line):
            raise ApiError(403, "任务不存在或不属于当前业务端")
        request_id = str(body.requestId)
        details = {"orderId": str(order_id), "contractId": body.contractId}
        previous = event_dao.by_request(connection, request_id)
        if previous:
            if (
                previous["event_type"] != EVENT
                or previous["task_id"] != task_id
                or previous["actor"] != actor
                or previous["details"] != details
            ):
                raise ApiError(409, "请求编号已用于其他操作")
            return

        # 回签按子采购单共享。合并视图传原任务 ID，不能以任意锚点撤销别的订单。
        ids = task_dao.current_ids_by_orders(connection, [order_id])
        if task_id not in ids:
            raise ApiError(409, "任务与子采购单的关联已变化，请刷新后核实")
        tasks = task_dao.by_ids(connection, ids, lock=True)
        lines = task_line_dao.by_tasks(connection, ids)
        linked = {
            row["task_id"]
            for row in lines
            if row["purchase_order_id"] == order_id and row["status"] != "superseded"
        }
        if linked != set(ids) or any(t["business_line"] != anchor["business_line"] for t in tasks):
            raise ApiError(409, "子采购单关联任务已变化，请刷新后核实")
        contract = signed_contract_dao.latest(connection, order_id, lock=True)
        if not contract or not contract["active"] or str(contract["id"]) != body.contractId:
            raise ApiError(409, STALE)
        block = linked_revoke_block(
            task_id,
            [
                (task["id"], revoke_block(task, contract, basis_guard.reason(connection, task["id"])))
                for task in tasks
            ],
        )
        if block:
            raise ApiError(409, block)

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if signed_contract_dao.revoke(connection, contract["id"], now) != 1:
            raise ApiError(409, STALE)
        reason = f"撤销子采购单 {contract['order_no']} 的回签登记，共享盘文件未改动"
        for task in tasks:
            event_dao.append(
                connection,
                {
                    "task_id": task["id"],
                    "from_status": task["status"],
                    "to_status": task["status"],
                    "event_type": EVENT,
                    "actor": actor,
                    "reason": reason,
                    "details": details,
                    "request_id": request_id if task["id"] == task_id else None,
                },
                now,
            )
        refresh_tasks(connection, ids, actor, reason, now)
