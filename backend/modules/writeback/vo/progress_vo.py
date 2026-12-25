"""回写详情的进度、账单开票情况与写入前核对；全部由冻结请求和 NS 返回推得，不重新查询或改动正文。"""

from decimal import Decimal

from backend.core.errors import ApiError

from ..policy.preview_policy import money
from ..policy.registration_policy import require_clear_registration
from .order_vo import candidates_view, preview_view

RESULT_LABELS = {
    "pending": "待写入",
    "executing": "写入中",
    "not_written": "未写入",
    "updated": "已更新",
    "not_updated": "未更新",
    "unknown": "待核实",
}


def _step(key, label, state, description=""):
    return {"key": key, "label": label, "state": state, "description": description}


def steps(task, request, capability):
    """四个固定节点；attention 表示停在该节点且需要人工处理。"""
    state = task["state"]
    bills = sum(len(order["bills"]) for order in (task["candidates"] or {}).get("purchaseOrders", []))
    found = f"查到 {bills} 张账单"
    record = (request or {}).get("ns_record_id")
    query, match, write = ("waiting", ""), ("waiting", ""), ("waiting", "")
    approved = ("done", "已生成回写任务")
    if state == "stale":
        approved = ("attention", "审核内容已变化")
    elif state == "queued":
        query = ("current", "等待查询")
    elif state == "waiting_bill":
        query = ("current", "NS 暂无可用账单")
    elif state == "needs_confirmation":
        query, match = ("done", found), ("current", "待人工确认")
    elif state == "needs_preview":
        query, match = ("done", found), ("current", "待核对金额")
    elif state == "conflict":
        query = ("done", found)
        match = ("done", "已匹配") if request else ("skipped", "")
        write = ("done", "NS 已有登记，未重复写入")
    elif state == "blocked":
        if not task["candidates"]:
            query = ("attention", "查询未完成")
        elif not request:
            query, match = ("done", found), ("attention", "未通过核对")
        else:
            query, match, write = ("done", found), ("done", "已匹配"), ("attention", "未写入")
    else:
        query, match = ("done", found), ("done", "已匹配")
        write = {
            "ready": ("current", "待写入" if capability["allowed"] else "暂不能写入"),
            "executing": ("current", "正在写入"),
            "applied": ("done", f"已登记，记录 {record}" if record else "已登记"),
            "partial": ("attention", "只写入了一部分"),
            "unknown": ("attention", "结果待核实"),
        }[state]
    return [
        _step("approved", "发票比对通过", *approved),
        _step("query", "查询 NS 账单", *query),
        _step("match", "匹配账单与金额", *match),
        _step("write", "写入 NS", *write),
    ]


def _known_bills(result):
    """最近一次能逐张核对的 NS 返回；补写未改动账单时沿用原写入返回。"""
    while isinstance(result, dict):
        for source in (result.get("repair"), result):
            if isinstance(source, dict) and isinstance(source.get("bills"), list):
                return {item.get("billId"): item for item in source["bills"] if isinstance(item, dict)}
        result = result.get("previous")
    return {}


def _bill_results(task, request):
    state = request["state"]
    bill_ids = [row["billId"] for row in request["preview"]]
    if state == "applied":
        return dict.fromkeys(bill_ids, "updated")
    if state == "unknown":
        return dict.fromkeys(bill_ids, "unknown")
    # 补写期间也处于 executing，已更新的账单不能退回写入前金额。
    if state == "partial" or (state == "executing" and request["ns_record_id"]):
        known = _known_bills(request["result"])

        def outcome(bill_id):
            item = known.get(bill_id) or {}
            if item.get("verified") is True:
                return "updated"
            # FAILED 可能是保存后回读失败，不能断定账单没有改动；只有未尝试的账单可确认未更新。
            return "not_updated" if item.get("status") == "NOT_ATTEMPTED" else "unknown"

        return {bill_id: outcome(bill_id) for bill_id in bill_ids}
    waiting = state == "executing" or (state == "pending" and task["state"] in ("ready", "needs_preview"))
    return dict.fromkeys(bill_ids, state if waiting else "not_written")


def _percent(part, total):
    if total <= 0:
        return "0.00"
    return format(min(max(part / total * 100, Decimal(0)), Decimal(100)), ".2f")


def bill_usage(task, request):
    """逐张账单的金额、已开票与剩余开票金额；结果待核实时当前金额为空串，不猜测 NS 现值。"""
    if not request:
        return []
    bills = {
        bill["billId"]: bill
        for order in (candidates_view(task) or {}).get("purchaseOrders", [])
        for bill in order["bills"]
    }
    results = _bill_results(task, request)
    rows = []
    for line in preview_view(task, request["preview"]):
        bill = bills.get(line["billId"], {})
        amount, available = Decimal(line["amount"]), Decimal(line["available"])
        # NS 查询契约：剩余可开票 = 账单金额 − 已开票；旧快照缺账单时按同一关系还原。
        total = Decimal(bill.get("totalInvoiceAmount") or Decimal(line["before"]) + available)
        before = {"billed": line["before"], "remaining": money(available)}
        after = {"billed": line["after"], "remaining": money(available - amount)}
        result = results[line["billId"]]
        current = {"updated": after, "unknown": {"billed": "", "remaining": ""}}.get(result, before)
        rows.append(
            {
                "billId": line["billId"],
                "billNumber": line["billNumber"],
                "purchaseOrderNo": line["purchaseOrderNo"],
                "subsidiaryName": bill.get("subsidiaryName", ""),
                "total": money(total),
                "amount": line["amount"],
                "before": before,
                "after": after,
                "current": current,
                "beforePercent": _percent(Decimal(line["before"]), total),
                "amountPercent": _percent(amount, total),
                "consistent": line["consistent"],
                "detailsTotal": line["detailsTotal"],
                "difference": line["difference"],
                "result": result,
                "resultLabel": RESULT_LABELS[result],
            }
        )
    return rows


def checks(task, request, plan_issue):
    """写入前核对的展示结论；真正放行仍由确认和执行接口重新校验。"""
    if not request:
        return None
    preview = request["preview"]
    total = sum((Decimal(row["amount"]) for row in preview), Decimal(0))
    try:
        require_clear_registration(task, task["candidates"])
        registration = task["reason"] if task["state"] == "conflict" else ""
    except ApiError as error:
        registration = error.message
    found = [
        ("ownership", "账单的母采购单和供应商一致", plan_issue),
        (
            "amount",
            "本次金额合计等于发票含税金额",
            ""
            if total == Decimal(request["payload"]["invoice"]["amount"])
            else "金额合计不一致，请重新查询账单",
        ),
        (
            "capacity",
            "账单剩余开票金额足够",
            ""
            if all(Decimal(row["amount"]) <= Decimal(row["available"]) for row in preview)
            else "本次金额超过剩余开票金额",
        ),
        ("registration", "NS 没有同号发票", registration),
        (
            "consistent",
            "账单已开票金额与明细一致",
            ""
            if all(row["consistent"] for row in preview)
            else "有账单不一致，请核对差额；原有差额不会被修正",
        ),
    ]
    items = [
        {"key": key, "label": label, "passed": not issue, "reason": issue} for key, label, issue in found
    ]
    failed = sum(not item["passed"] for item in items)
    return {
        "passed": not failed,
        "summary": f"{failed} 项须核对" if failed else f"{len(items)} 项全部通过",
        "items": items,
    }
