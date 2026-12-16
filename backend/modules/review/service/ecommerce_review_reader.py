"""电商海关与财务工作区共用的版本进度。"""

from ..dao import customs_approval_dao, ecommerce_finance_dao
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
            status="approved" if finance else "blocked" if historical else "pending",
            label="已通过" if finance else "历史单审" if historical else "待审核",
        ),
        customs=customs,
        status=status,
        label=label,
        reason=reason,
        nextStep=step,
        linked=bool(approval),
        taskIds=[str(value) for value in ids],
    )


def task_progress(connection, receipt, view, origin, source, task_reader):
    if origin["sourceSystem"] != "logistics":
        return ApprovalProgress(
            finance=ApprovalStatus(status="blocked", label="待海关审核"),
            customs=ApprovalStatus(status="blocked", label=origin["sourceLabel"], reason=view.reason),
            status="blocked",
            label="开票待核实",
            reason=view.reason,
            nextStep="details",
        )
    approval = (
        customs_approval_dao.current(connection, receipt, origin["sourceId"], source["contentSha256"])
        if source and view.approved
        else None
    )
    key = approval["id"] if approval else None
    finance = ecommerce_finance_dao.by_approvals(connection, [key]).get(key) if key else None
    outcome = (
        task_reader(connection, [], customs_approval_ids=[key]).get(key, {}) if key and task_reader else {}
    )
    return _progress(
        ApprovalStatus(status="approved" if approval else "pending", label=view.label, reason=view.reason),
        approval,
        finance,
        outcome,
        title=source.get("title") if source else None,
    )
