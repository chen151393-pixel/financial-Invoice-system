"""电商海关与财务工作区共用的版本进度。"""

from ..dao import ecommerce_finance_dao
from ..policy.customs_origin_policy import apply_origin
from ..policy.ecommerce_invoicing_policy import EXEMPT_REASON, ecommerce_invoicing_reason
from ..vo.approval_progress_vo import ApprovalProgress, ApprovalStatus


def _progress(customs, approval, finance, outcome, *, title, missing=False, has_orders=True):
    invoice_block = ecommerce_invoicing_reason(title)
    ids = [] if invoice_block == EXEMPT_REASON else sorted(outcome.get("ids", []))
    historical = bool(ids and not finance and not outcome.get("missing_basis"))
    if not approval:
        status, label = (
            ("missing_receipt", "等待海关回执") if missing else ("waiting_customs", "等待海关审核")
        )
        reason = "请先导入对应报关单的海关回执" if missing else "海关审核通过后，才能进行财务审核"
        step = "import" if missing else "customs"
    elif finance and invoice_block == EXEMPT_REASON:
        status, label, reason, step = "not_required", "无需开票", invoice_block, "details"
    elif historical or (finance and ids and not outcome.get("missing_basis")):
        status, label, reason, step = "created", "已生成任务", "", "tasks"
    elif finance and invoice_block:
        status, label, reason, step = "rule_pending", "待确认开票规则", invoice_block, "details"
        ids = []
    elif finance:
        status, label, step = "no_task", "待恢复开票任务", "customs"
        reason = "双审已通过，请在海关回执核实后恢复开票任务及开票依据"
    elif not has_orders:
        status, label, reason, step = "blocked", "待补齐子采购", "请核实海关审核及子采购来源", "customs"
    else:
        status, label, step = "waiting_finance", "等待财务审核", "finance"
        if invoice_block:
            reason = f"核对整单子采购后完成财务审核。{invoice_block}"
        else:
            reason = "财务审核通过后补齐开票依据" if ids else "核对整单子采购合同后生成开票任务"
    return ApprovalProgress(
        finance=ApprovalStatus(
            status="approved" if finance else "pending",
            label="已通过" if finance else "历史单审" if historical else "待审核",
            reason="任务生成时没有财务审核，可补做；NS 回写需要海关和财务双审" if historical else "",
        ),
        customs=customs,
        status=status,
        label=label,
        reason=reason,
        nextStep=step,
        linked=bool(approval),
        supplement=bool(approval) and historical,
        taskIds=[str(value) for value in ids],
    )


def task_progresses(connection, views, origins, task_reader):
    """一次读取列表所有电商财务版本与开票任务。"""
    ids = sorted({approval["id"] for _, _, approval in views.values() if approval})
    finance = ecommerce_finance_dao.by_approvals(connection, ids) if ids else {}
    outcomes = task_reader(connection, [], customs_approval_ids=ids) if ids and task_reader else {}
    result = {}
    for receipt_id, (view, source, approval) in views.items():
        origin = origins[receipt_id]
        if origin["sourceSystem"] != "logistics":
            view = apply_origin(view, origin, None)
            result[receipt_id] = ApprovalProgress(
                finance=ApprovalStatus(status="blocked", label="待海关审核"),
                customs=ApprovalStatus(status="blocked", label=origin["sourceLabel"], reason=view.reason),
                status="blocked",
                label="开票待核实",
                reason=view.reason,
                nextStep="details",
            )
            continue
        key = approval["id"] if approval else None
        result[receipt_id] = _progress(
            ApprovalStatus(
                status="approved" if approval else "pending", label=view.label, reason=view.reason
            ),
            approval,
            finance.get(key),
            outcomes.get(key, {}),
            title=source.get("title") if source else None,
        )
    return result
