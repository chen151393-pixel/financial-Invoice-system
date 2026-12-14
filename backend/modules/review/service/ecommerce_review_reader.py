"""单审回执的任务进度，历史任务缺少冻结依据时沿用恢复入口。"""

from ..dao import customs_approval_dao
from ..vo.approval_progress_vo import ApprovalProgress, ApprovalStatus


def task_progress(connection, receipt, view, origin, source, task_reader):
    """电商单审的真实任务进度；读取任务经应用注入的只读门面。"""
    if origin["sourceSystem"] != "logistics":
        return ApprovalProgress(
            finance=ApprovalStatus(status="blocked", label="不适用（电商单审）"),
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
    outcome = {}
    if approval and task_reader:
        outcome = task_reader(connection, [], customs_approval_ids=[approval["id"]]).get(approval["id"], {})
    ids = outcome.get("ids", [])
    if outcome.get("missing_basis"):
        status, label = "no_task", "待补齐开票依据"
        reason = "已有任务缺少开票依据，请恢复开票任务；保留原审核和通知记录"
    elif ids:
        status, label, reason = "created", "已生成任务", ""
    elif approval:
        status, label = "no_task", "待恢复开票任务"
        reason = "当前审核没有对应的有效开票任务，请重新核实审核以恢复生成"
    else:
        status, label, reason = "waiting_customs", "等待海关审核", view.reason
    return ApprovalProgress(
        finance=ApprovalStatus(status="blocked", label="不适用（电商单审）"),
        customs=ApprovalStatus(
            status="approved" if view.approved else "pending", label=view.label, reason=view.reason
        ),
        status=status,
        label=label,
        reason=reason,
        nextStep="tasks" if status == "created" else "customs",
        taskIds=[str(value) for value in sorted(ids)],
    )
