"""工作台任务只读门面：复用跟进金额口径，保留未知金额；当前节点与开票跟进任务台同一判定。"""

from collections import defaultdict
from datetime import UTC
from decimal import Decimal

from backend.modules.source.public import workbench_line_labels

from ..dao import notification_dao, workbench_task_dao
from ..policy.board_policy import NODE_LABELS
from ..policy.followup_policy import amounts
from ..policy.task_policy import OPEN_STATUSES, STATUS_LABELS, STATUS_REASONS
from .board_facts import board_facts
from .supplier_scope_reader import groups_for_tasks


def waiting_days(created_at, now):
    created = created_at if created_at.tzinfo else created_at.replace(tzinfo=UTC)
    return max(0, (now - created).days)


UNBOUND_NAME_LIMIT = 5


def unbound_notify_suppliers(connection, tasks):
    """tasks：workbench_tasks 的结果（调用方可先按账套筛选）。
    处于“待通知供应商”节点、但当前采购抬头没有有效企微群绑定记录的任务，按供应商汇总：
    {suppliers: 家数, tasks: 任务数, names: 任务最多的前 5 家名称}。
    优先读取抬头配置，未独立维护时沿用默认群；停用但保留的绑定不算未绑定。"""
    bindings = groups_for_tasks(connection, tasks)
    found = defaultdict(lambda: {"tasks": 0, "name": ""})
    for task in tasks:
        if task["node"] != "notification" or bindings.get(task["id"]):
            continue
        own = found[task["supplier_id"]]
        own["tasks"] += 1
        own["name"] = own["name"] or task["supplier"]
    ranked = sorted(found.values(), key=lambda row: (-row["tasks"], row["name"]))
    return {
        "suppliers": len(found),
        "tasks": sum(row["tasks"] for row in ranked),
        "names": [row["name"] for row in ranked[:UNBOUND_NAME_LIMIT]],
    }


def workbench_tasks(connection, now, *, task_ids=None, business_line=None, include_sent=True):
    tasks, lines = workbench_task_dao.read(connection, task_ids, business_line=business_line)
    context = workbench_line_labels(connection, [line["purchase_line_id"] for line in lines])
    grouped = defaultdict(list)
    for line in lines:
        grouped[line["task_id"]].append(line)
    # 此入口只消费节点，不展示来源阻断原因；金额仍基于完整任务行，节点沿用同一套事实规则。
    open_tasks = [task for task in tasks if task["status"] in OPEN_STATUSES]
    facts = board_facts(
        connection,
        open_tasks,
        node_only=True,
        known_lines=[line for task in open_tasks for line in grouped[task["id"]]],
    )
    # 真实通知按发送记录判定，不受节点越过（未通知即收票）影响
    notified = (
        set(notification_dao.latest_sent_by_tasks(connection, [task["id"] for task in tasks]))
        if include_sent
        else None
    )
    result = []
    for task in tasks:
        own = grouped[task["id"]]
        sources = [context.get(line["purchase_line_id"], {}) for line in own]
        outstanding, _, _ = amounts(own)
        result.append(
            {
                **task,
                "outstanding": outstanding,
                "received": sum((line["received_amount"] for line in own), Decimal(0)),
                # 应开合计；任一行应开金额缺失时为空，不以部分金额冒充
                "expected": None
                if not own or any(line["expected_amount"] is None for line in own)
                else sum((line["expected_amount"] for line in own), Decimal(0)),
                "supplier": next(
                    (s["supplier_name"] for s in sources if s.get("supplier_name")), "供应商待确认"
                ),
                "orders": sorted({s["order_no"] for s in sources if s.get("order_no")}),
                "status_label": STATUS_LABELS[task["status"]],
                "status_reason": STATUS_REASONS[task["status"]],
                # 未完成任务自生成起的天数；已完成任务为 None
                "waiting_days": waiting_days(task["created_at"], now)
                if task["status"] in OPEN_STATUSES
                else None,
                # 开票跟进节点：未完成任务按事实判定，已完成为 done
                "node": facts[task["id"]]["node"] if task["id"] in facts else "done",
                "node_label": NODE_LABELS[facts[task["id"]]["node"] if task["id"] in facts else "done"],
                "notified": task["id"] in notified if notified is not None else None,
            }
        )
    return result
