"""准备任务查询、人工目标确认与写入请求冻结；NS 写入调用在 execute_service。"""

import hashlib
from uuid import uuid4

from backend.core.config import DEFAULT_WRITEBACK_TAIL_LIMIT
from backend.core.errors import ApiError
from backend.core.write_lock import transaction
from backend.modules.identity.public import actor_names
from backend.modules.matching.public import writeback_invoice_ids

from ..dao import audit_dao, plan_dao, request_dao, task_dao
from ..policy.ecommerce_assignment import allocation_progress, can_assign, validate_splits
from ..policy.ecommerce_policy import require_account
from ..policy.list_policy import GROUP_STATES, group_counts
from ..policy.order_policy import expand_orders
from ..policy.plan_policy import validate_plan
from ..policy.preview_policy import build
from ..policy.write_gate import WriteGate
from ..vo.task_vo import detail, state_options, summary
from .queue_service import enqueue, now, read_snapshot, still_current


def require_user(actor):
    if actor.startswith("service:"):
        raise ApiError(403, "服务身份只读，不能确认或重新检查回写任务")


def require_invoice_line(line, result, task):
    if line and ((task and task["business_line"] != line) or result.get("businessLine") not in (None, line)):
        raise ApiError(403, "发票回写不属于当前业务端")


class TaskService:
    def __init__(
        self, engine, account, *, queue_enabled=True, gate=None, tail_limit=DEFAULT_WRITEBACK_TAIL_LIMIT
    ):
        self.engine, self.account, self.tail_limit = engine, account, tail_limit
        self.queue_enabled = queue_enabled
        self.gate = gate or WriteGate()

    def require_task(self, connection, task_id):
        task = task_dao.get(connection, task_id)
        if not task:
            raise ApiError(404, "任务不存在")
        return task

    def check_task_line(self, task_id, line):
        # 业务线在任务入队时冻结，所有按 ID 的页面读写都先核对，避免跨端失效或查询。
        if line:
            with self.engine.connect() as connection:
                if self.require_task(connection, task_id)["business_line"] != line:
                    raise ApiError(403, "回写任务不属于当前业务端")

    def list(self, criteria):
        with self.engine.connect() as connection:
            if connection.dialect.name == "mysql":
                connection = connection.execution_options(isolation_level="REPEATABLE READ")
            with connection.begin():
                by_state = task_dao.counts_by_state(connection, criteria)
                states = GROUP_STATES.get(criteria.group)
                total = sum(
                    count
                    for state, count in by_state.items()
                    if (not criteria.state or state == criteria.state) and (states is None or state in states)
                )
                rows = task_dao.page(connection, criteria, states) if total else []
        return {
            "businessLine": criteria.businessLine,
            "availability": {"allowed": True, "reason": ""},
            "items": [summary(row, self.gate) for row in rows],
            "total": total,
            "page": criteria.page,
            "pageSize": criteria.pageSize,
            "pages": max(1, (total + criteria.pageSize - 1) // criteria.pageSize),
            "counts": group_counts(by_state),
            "states": state_options(by_state),
        }

    def get(self, task_id, *, roles=()):
        with transaction(self.engine) as connection:
            task = self.require_task(connection, task_id)
            still_current(connection, task, self.tail_limit)
            task = self.require_task(connection, task_id)
            plan = plan_dao.get(connection, task["current_plan_id"]) if task["current_plan_id"] else None
            request = request_dao.by_plan(connection, plan["id"]) if plan else None
            busy = bool(task["lease_until"] and task["lease_until"] > now())
            audit = audit_dao.recent(connection, task_id)
            # 操作者显示为飞书人员姓名；原始标识仍保留在记录中
            names = actor_names(
                connection,
                [row["actor"] for row in audit]
                + [(plan or {}).get("body", {}).get("confirmedBy"), (request or {}).get("confirmed_by")],
            )
            return detail(
                task, plan, request, audit, busy, self.gate, now(), names, roles=roles, account=self.account
            )

    def invoice(self, invoice_id, *, line=None):
        with self.engine.connect() as connection:
            task = task_dao.current(connection, invoice_id)
            result = read_snapshot(connection, invoice_id, task, self.tail_limit)
            require_invoice_line(line, result, task)
        return {
            "ready": result["ready"],
            "reason": result["reason"],
            "task": summary(task, self.gate) if task else None,
        }

    def recheck(self, invoice_id, actor, *, line=None):
        require_user(actor)
        if not self.queue_enabled:
            raise ApiError(409, "自动入队已关闭，请由管理员启用后重新检查")
        with transaction(self.engine) as connection:
            if line:
                task = task_dao.current(connection, invoice_id)
                result = read_snapshot(connection, invoice_id, task, self.tail_limit)
                require_invoice_line(line, result, task)
            enqueue(connection, invoice_id, actor, tail_limit=self.tail_limit, historical=True)
        return self.invoice(invoice_id, line=line)

    def scan(self, after_id):
        if not self.queue_enabled:
            return 0
        with transaction(self.engine) as connection:
            ids = writeback_invoice_ids(connection, after_id)
            for invoice_id in ids:
                enqueue(connection, invoice_id, "system", tail_limit=self.tail_limit, historical=True)
        return ids[-1] if ids else 0

    def allocation_progress(self, task_id, body, actor, *, roles=()):
        """仅计算草稿。点击确认时重新核实审核快照、版本、归属及金额。"""
        require_user(actor)
        if not can_assign(roles):
            raise ApiError(403, "仅已授权的采购人员或管理员可分配电商账单")
        with self.engine.connect() as connection:
            task = self.require_task(connection, task_id)
        if task["business_line"] != "ecommerce":
            raise ApiError(409, "只有电商回写支持按原 PO 试算")
        if task["state"] != "needs_confirmation" or task["revision"] != body.revision:
            raise ApiError(409, "任务或候选版本已变化，请刷新后重试")
        require_account(task, self.account)
        progress, _ = allocation_progress(task, [item.model_dump() for item in body.billSplits])
        return progress

    def confirm(self, task_id, body, actor, *, roles=()):
        require_user(actor)
        digest = hashlib.sha256((actor + body.model_dump_json(exclude_none=True)).encode()).hexdigest()
        invalid = False
        with transaction(self.engine) as connection:
            task = self.require_task(connection, task_id)
            ecommerce = task["business_line"] == "ecommerce"
            if ecommerce and not can_assign(roles):
                raise ApiError(403, "仅已授权的采购人员或管理员可分配电商账单")
            if ecommerce != (body.billSplits is not None):
                raise ApiError(422, "账单分配方式与任务业务端不一致")
            if not still_current(connection, task, self.tail_limit):
                invalid = True
            else:
                previous = plan_dao.by_request(connection, task_id, str(body.requestId))
                if previous and previous["request_hash"] != digest:
                    raise ApiError(409, "请求编号已用于其他确认正文或身份")
                if not previous:
                    if (
                        body.revision != task["revision"]
                        or task["state"] != "needs_confirmation"
                        or (task["lease_until"] and task["lease_until"] > now())
                    ):
                        raise ApiError(409, "任务或候选版本已变化，请刷新后确认")
                    if ecommerce:
                        targets = validate_splits(
                            task, [t.model_dump() for t in body.billSplits], self.account
                        )
                    else:
                        selected = (
                            expand_orders(task, [t.model_dump() for t in body.orders])
                            if body.orders is not None
                            else [t.model_dump() for t in body.allocations]
                        )
                        targets = validate_plan(task, task["candidates"], selected)
                    save_plan(
                        connection,
                        task,
                        targets,
                        str(body.requestId),
                        digest,
                        actor,
                        body.evidence.strip(),
                        manual_ecommerce=ecommerce,
                    )
        if invalid:
            raise ApiError(409, "审核快照已失效，请重新核实发票分配")
        return self.get(task_id, roles=roles)


def save_plan(connection, task, targets, request_id, digest, actor, evidence, *, manual_ecommerce=False):
    stamp = now()
    body = {
        ("billSplits" if manual_ecommerce else "allocations"): targets,
        "evidence": evidence,
        "confirmedBy": actor,
        "confirmedAt": stamp.isoformat(),
        "candidates": task["candidates"],
        "approvalFingerprint": task["fingerprint"],
    }
    plan_id = plan_dao.add(
        connection,
        {
            "task_id": task["id"],
            "revision": task["revision"],
            "request_id": request_id,
            "request_hash": digest,
            "body": body,
            "confirmed_by": actor,
        },
        stamp,
    )
    # 方案冻结时同时冻结发送 NS 的正文；累计与明细不一致的账单须先人工确认预览。
    state, reason = "ready", "方案已冻结，等待写入 NS；查询额度未预留"
    try:
        payload, preview, needs_confirmation = build(task, targets, task["candidates"], str(uuid4()))
    except ApiError as error:
        state, reason = "blocked", error.message
    else:
        historical_check = task["historical"] and task["business_line"] == "ecommerce"
        tail = task["snapshot"].get("tail")
        needs_confirmation = needs_confirmation or historical_check or manual_ecommerce or bool(tail)
        request_dao.add(
            connection,
            {
                "task_id": task["id"],
                "plan_id": plan_id,
                "request_id": payload["requestId"],
                "payload": payload,
                "preview": preview,
                "needs_confirmation": needs_confirmation,
                "state": "pending",
            },
            stamp,
        )
        if needs_confirmation:
            state = "needs_preview"
            reason = (
                "采购已分配账单，请核对原 PO 及各张账单金额后确认预览"
                if manual_ecommerce
                else "历史电商任务，请核对原 PO 及账单预览后确认"
                if historical_check
                else "本次金额含票面尾差，请核对回写预览后确认"
                if tail
                else "账单累计已收与明细合计不一致，请核对回写预览后确认"
            )
            if tail:
                reason += f"（含票面尾差 {tail['amount']} 元）"
    task_dao.change(
        connection,
        task["id"],
        {"current_plan_id": plan_id, "state": state, "reason": reason, "revision": task["revision"] + 1},
        stamp,
    )
    audit_dao.add(
        connection, task["id"], "plan_confirmed", actor, {"planId": str(plan_id), "evidence": evidence}, stamp
    )
