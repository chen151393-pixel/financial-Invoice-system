"""任务、任务行、状态历史与步骤的展示转换；金额与数量保持 Decimal 原值转为字符串。"""

from datetime import UTC

from backend.core.unit_labels import unit_label

from ..policy.followup_policy import fields as followup_fields
from ..policy.stage_policy import STAGE_LABELS, task_stage
from ..policy.task_policy import LINE_STATUS_LABELS, STATUS_LABELS, event_label, status_reason
from ..vo.capability import Capability
from ..vo.task_vo import TaskCounts, TaskEvent, TaskLine, TaskStep, TaskSummary

UNKNOWN_SUPPLIER = "供应商待确认"
UNKNOWN_COMPANY = "采购公司待确认"


def iso(value):
    return value.replace(tzinfo=UTC).isoformat() if value else None


def text(value):
    if value is None:
        return ""
    # Decimal 去掉尾随零但不使用科学计数法，与审核页显示一致。
    return format(value.normalize(), "f") if hasattr(value, "normalize") else str(value)


def expected_total(lines):
    """全部任务行应开金额都已知时返回合计，否则为空（不以部分金额冒充总额）。"""
    amounts = [line["expected_amount"] for line in lines]
    return text(sum(amounts)) if amounts and all(amount is not None for amount in amounts) else None


def order_numbers(lines, names):
    order_ids = sorted({line["purchase_order_id"] for line in lines})
    return sorted(names["orders"].get(order_id) or "单号缺失" for order_id in order_ids)


def summary(task, lines, names, contact=None):
    supplier = names["suppliers"].get(task["supplier_id"]) or {}
    numbers = order_numbers(lines, names)
    ecommerce = task["business_line"] == "ecommerce"
    origin = names.get("logistics", {}).get(task.get("logistics_declaration_id")) or {}
    company = names["companies"].get(task["company_id"])
    record_no = task["record_no"] or ""
    # 保留既有记录标识供历史与通知附件消歧，柜号单独返回。
    if ecommerce and not record_no:
        record_no = numbers[0] if numbers else ""
    return TaskSummary(
        businessLine=task["business_line"],
        id=str(task["id"]),
        account=task.get("source_scope") or task["ns_account"] or "",
        recordNumber=record_no,
        declarationNumber=(origin.get("declarationNo") or "")
        if ecommerce
        else (names.get("declarations", {}).get(task["customs_declaration_id"]) or {}).get("declaration_no")
        or "",
        containerNo=origin.get("containerNo") or "",
        supplier=supplier.get("name") or UNKNOWN_SUPPLIER,
        company=company or (origin.get("title") or "").strip() or UNKNOWN_COMPANY,
        currency=task["currency"] or "",
        status=task["status"],
        statusLabel=STATUS_LABELS[task["status"]],
        stage=task_stage(task["status"]) or "",
        stageLabel=STAGE_LABELS.get(task_stage(task["status"]) or "", ""),
        reason=status_reason(task["status"], task["business_line"]),
        createdAt=iso(task["created_at"]),
        reviewRevision=task["review_revision"],
        predecessorTaskIds=[str(i) for i in task["predecessor_task_ids"] or []],
        orderNumbers=numbers,
        lineCount=len(lines),
        expectedAmount=expected_total(lines),
        **followup_fields(task, lines, contact),
    )


def counts(status_counts):
    # 资料待补齐（发票已收齐）计入待处理，不计入待开票
    waiting = (
        status_counts.get("documents_pending", 0)
        + status_counts.get("notify_pending", 0)
        + status_counts.get("documents_incomplete", 0)
    )
    open_count = (
        status_counts.get("documents_pending", 0)
        + status_counts.get("notify_pending", 0)
        + status_counts.get("awaiting_invoice", 0)
        + status_counts.get("partially_received", 0)
    )
    return TaskCounts(
        tasks=sum(status_counts.values()),
        awaitingInvoice=open_count,
        completed=status_counts.get("completed", 0),
        needsAttention=waiting,
    )


def lines(rows, names, currency):
    result = []
    for row in rows:
        item = names["lines"].get(row["purchase_line_id"]) or {}
        result.append(
            TaskLine(
                id=str(row["id"]),
                purchaseBasisId=str(row["purchase_basis_id"]) if row["purchase_basis_id"] else None,
                ledgerSha256=row["ledger_sha256"],
                requiresReview=row["requires_review"],
                pendingQuantity=text(row["pending_quantity"]),
                pendingAmount=text(row["pending_amount"]),
                close=Capability(
                    allowed=row["status"] in ("open", "partial")
                    and not row["requires_review"]
                    and bool(row["ledger_sha256"]),
                    reason="存在待复核依据或占用，先核实"
                    if row["requires_review"]
                    else "该行已结束或被替代，无需登记"
                    if row["status"] not in ("open", "partial")
                    else "账本尚未就绪，请刷新后核实"
                    if not row["ledger_sha256"]
                    else "按当前依据与账本登记差异结束",
                ),
                order=names["orders"].get(row["purchase_order_id"]) or "",
                name=item.get("declaration_name") or item.get("item_name") or "",
                specification=item.get("specification") or "",
                quantity=text(row["expected_quantity"]),
                unit=unit_label(row["unit"], names.get("units")),
                amount=text(row["expected_amount"]),
                currency=currency or "",
                receivedQuantity=text(row["received_quantity"]),
                receivedAmount=text(row["received_amount"]),
                status=row["status"],
                statusLabel="按差异结束"
                if row["closed_with_difference"]
                else LINE_STATUS_LABELS[row["status"]],
            )
        )
    return result


def events(rows):
    return [
        TaskEvent(
            at=iso(row["occurred_at"]),
            actor=row["actor"],
            label={
                "difference_closed": "人工按差异结束",
                "evidence_linked": "关联报关审核证据",
                "migration_review_required": "历史依据待复核",
                "wecom_delivery": "企微通知进度",
                "supplier_notice_scope": "保存供应商合并通知",
                "contract_recovered": "子采购合同补存成功",
                "signed_contract_revoked": "撤销回签合同上传",
            }.get(row["event_type"])
            or event_label(
                row["from_status"],
                row["to_status"],
                ecommerce=bool((row.get("details") or {}).get("logisticsDeclarationId")),
            ),
            reason=row["reason"] or "",
        )
        for row in rows
    ]


CONTRACT = "子采购合同"
# 被后续事实越过、但自身事实未发生的节点说明
SKIPPED = {
    "documents": "子采购合同未归档，完结前需补齐",
    "notification": "未通知即收票",
}


def documents_description(documents_ready, missing, business_line="trade"):
    """资料准备节点只表达子采购合同是否归档；其余完结仍缺的资料一并列出，避免误读为资料已齐。"""
    if business_line == "ecommerce":
        # 电商合同随通知实时生成，不落共享盘，没有归档动作可以表达
        others = [name for name in missing if name != CONTRACT]
        return f"合同随通知生成；完结仍缺：{'、'.join(others)}" if others else "合同随通知实时生成"
    if not documents_ready:
        return "保存子采购合同到共享盘"
    others = [name for name in missing if name != CONTRACT]
    return f"子采购合同已归档；完结仍缺：{'、'.join(others)}" if others else "子采购合同已归档"


def steps(
    status,
    documents_ready,
    notification_sent,
    notification_label,
    completion_reason="",
    missing=(),
    business_line="trade",
):
    """六个节点各按自身事实判断是否完成（发票可能先于合同或通知到达）。

    进度按已发生的业务事实推进：当前节点为最后一个已完成节点之后的第一个未完成节点；
    其前未发生的节点标为 skipped（如已收票但没有通知记录 → 通知节点"未通知即收票"），
    不改变通知记录本身，真实通知统计仍按发送记录计算。
    """
    received = status in ("partially_received", "documents_incomplete", "completed")
    invoiced = status in ("documents_incomplete", "completed")
    completed = status == "completed"
    review_label = "海关审核" if business_line == "ecommerce" else "财务审核"
    # 节点标识与详情页分区、采购任务台的节点筛选一致
    nodes = [
        ("review", review_label, "审核已通过", True),
        (
            "documents",
            "资料准备",
            documents_description(documents_ready, missing, business_line),
            documents_ready,
        ),
        ("notification", "通知供应商", notification_label, notification_sent),
        ("invoices", "等待收票", "已收到发票" if received else "等待供应商开票", received),
        (
            "comparison",
            "发票比对",
            "各子采购单收票已结束" if invoiced else "收票后在发票比对页审核",
            invoiced,
        ),
        ("completion", "完成", "已完成" if completed else completion_reason or "尚未完成", completed),
    ]
    reached = max(index for index, node in enumerate(nodes) if node[3])
    live = status not in ("superseded", "completed")
    current = (
        next((index for index in range(reached + 1, len(nodes)) if not nodes[index][3]), None)
        if live
        else None
    )
    result = []
    for index, (key, label, description, done) in enumerate(nodes):
        if done:
            state = "done"
        elif index < reached:
            state, description = "skipped", SKIPPED.get(key, description)
        else:
            state = "current" if index == current else "waiting"
        result.append(TaskStep(key=key, label=label, description=description, state=state))
    return result
