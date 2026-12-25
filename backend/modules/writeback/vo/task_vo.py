"""页面仅展示后端状态和允许动作。"""

from decimal import Decimal

from backend.core.errors import ApiError

from ..policy.ecommerce_assignment import allocation_progress, can_assign, require_frozen_targets
from ..policy.ecommerce_policy import require_account
from ..policy.list_policy import GROUP_STATES
from ..policy.registration_policy import require_clear_registration
from ..policy.repair_policy import repair_allowed
from ..policy.state_policy import WRITTEN_STATES, stuck
from .order_vo import candidates_view, orders, parent_identity, parent_orders, plan_view, preview_view
from .progress_vo import bill_usage, checks, steps

LABELS = {
    "queued": "待匹配账单",
    "waiting_bill": "等待账单",
    "needs_confirmation": "待确认账单",
    "needs_preview": "待确认回写预览",
    "ready": "待写入 NS",
    "executing": "正在写入 NS",
    "applied": "NS 已登记",
    "conflict": "NS 已有同号登记",
    "partial": "部分写入，待核实",
    "unknown": "结果不明，待核实",
    "blocked": "待处理",
    "stale": "审核已失效",
}


def iso(value):
    # 库内统一存 UTC，明确带 Z，页面按北京时间显示。
    return value.isoformat() + "Z" if value else None


def state_options(by_state):
    groups = {state: group for group, states in GROUP_STATES.items() for state in states}
    return [
        {"state": state, "label": label, "group": groups[state], "count": by_state.get(state, 0)}
        for state, label in LABELS.items()
    ]


def writeback(task, gate):
    if task["state"] == "applied":
        return {"allowed": False, "reason": "NS 已登记"}
    if task["state"] != "ready":
        return {"allowed": False, "reason": LABELS[task["state"]]}
    try:
        require_clear_registration(task, task["candidates"])
    except ApiError as error:
        return {"allowed": False, "reason": error.message}
    allowed, reason = gate.check(task)
    return {"allowed": allowed, "reason": reason}


def summary(task, gate):
    return {
        "id": str(task["id"]),
        "businessLine": task["business_line"],
        "taskNo": task["task_no"],
        "invoiceId": str(task["invoice_id"]),
        "invoiceNo": task["invoice_no"],
        "vendorName": task["vendor_name"],
        "parentOrders": parent_orders(task),
        "amount": format(Decimal(task["amount"]), ".2f"),
        "state": task["state"],
        "stateLabel": LABELS[task["state"]],
        "reason": task["reason"],
        "revision": task["revision"],
        "historical": task["historical"],
        "updatedAt": iso(task["updated_at"]),
        "writeback": writeback(task, gate),
    }


def request_view(task, request, names=None):
    if not request:
        return None
    return {
        "requestId": request["request_id"],
        "state": request["state"],
        "invoice": request["payload"]["invoice"],
        "preview": preview_view(task, request["preview"]),
        "needsConfirmation": request["needs_confirmation"],
        "confirmedBy": request["confirmed_by"],
        "confirmedByName": (names or {}).get(request["confirmed_by"], request["confirmed_by"] or ""),
        "confirmedAt": iso(request["confirmed_at"]),
        "nsRecordId": request["ns_record_id"],
        "sentAt": iso(request["sent_at"]),
        "finishedAt": iso(request["finished_at"]),
    }


def detail(task, plan, request, audit, busy, gate, stamp, names=None, *, roles=(), account):
    """names：操作者标识 → 显示名称（identity 门面），缺省时原样显示标识。"""
    names = names or {}
    snapshot = task["snapshot"]
    rows = []
    for row in snapshot["allocations"]:
        source = snapshot["sources"][str(row["purchase_line_id"])]
        rows.append(
            {
                "allocationId": str(row["id"]),
                "orderNo": source["order_no"],
                "parentOrderNo": source["parent_number"],
                "parentOrderId": parent_identity(task, source),
                "amount": format(Decimal(row["amount"]), ".2f"),
            }
        )
    halted = stuck(task, request, stamp)
    repair = repair_allowed(task, request, gate)
    capability = writeback(task, gate)
    plan_issue = ""
    try:
        if task["state"] in ("needs_confirmation", "ready", "needs_preview"):
            require_account(task, account)
        if plan and task["state"] in ("ready", "needs_preview"):
            require_frozen_targets(task, plan["body"], account)
    except ApiError as error:
        plan_issue = (
            error.message
            if task["business_line"] == "ecommerce"
            else "历史方案按明细拆分了子采购单，请重新查询账单并按整单确认"
        )
        capability = {"allowed": False, "reason": plan_issue}
    confirm = task["state"] == "needs_confirmation" and not busy and not plan_issue
    if confirm and task["business_line"] == "ecommerce" and not can_assign(roles):
        confirm = False
        plan_issue = "请由已授权的采购人员或管理员分配电商账单"
    return {
        **summary(task, gate),
        "writeback": capability,
        "reason": plan_issue or task["reason"],
        "allocations": rows,
        "orders": orders(task),
        "allocationProgress": allocation_progress(task, [])[0]
        if confirm and task["business_line"] == "ecommerce"
        else None,
        "invoice": snapshot["invoice"],
        # 票面尾差：已计入本次金额的差额与匹配时的审核说明；没有尾差为 None
        "tail": {key: snapshot["tail"][key] for key in ("amount", "note")} if snapshot.get("tail") else None,
        "candidates": candidates_view(task),
        "plan": plan_view(task, plan, names),
        "request": request_view(task, request, names),
        "steps": steps(task, request, capability),
        "billUsage": bill_usage(task, request),
        "checks": checks(task, request, plan_issue),
        "audit": [
            {
                "action": a["action"],
                "actor": a["actor"],
                "actorName": names.get(a["actor"], a["actor"]),
                "detail": a["detail"],
                "at": iso(a["created_at"]),
            }
            for a in audit
        ],
        "actions": {
            "refresh": task["state"] not in ("stale", *WRITTEN_STATES) and not busy,
            "confirm": confirm,
            "confirmPreview": task["state"] == "needs_preview" and not busy and not plan_issue,
            "execute": capability["allowed"] and not busy,
            # 账单补写：部分写入且已建发票记录；不满足时附原因，页面按需展示
            "repair": repair[0] and not busy,
            "resolve": task["state"] in ("unknown", "partial") or halted,
            "markNotWritten": task["state"] == "unknown" or halted,
        },
        "repair": {"allowed": repair[0] and not busy, "reason": repair[1]},
        "querying": busy,
    }
