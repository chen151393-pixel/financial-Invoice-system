"""电商任务的依据有效性：海关审核记录仍对应当前回执版本才可继续办理。

电商没有财务审核与采购依据行，依据校验从 purchase_basis 换成海关审核 + 物流来源摘要；
调用方仍须自行核对物流来源是否换版（source 门面）。
"""

from ..dao import customs_approval_dao
from ..vo.approval_progress_vo import ApprovalProgress, ApprovalStatus


def ecommerce_approvals_current(connection, approval_ids):
    """{审核 ID: {declaration_id, source_sha256}}；只含仍对应当前回执版本的审核。"""
    return customs_approval_dao.current_by_ids(connection, approval_ids)


def task_progress(connection, receipt, view, origin, source, task_reader):
    """电商单审的真实任务进度；读取任务经应用注入的只读门面。"""
    approval = (
        customs_approval_dao.current(connection, receipt, origin["sourceId"], source["contentSha256"])
        if source and view.approved
        else None
    )
    ids = []
    if approval and task_reader:
        ids = task_reader(connection, [], customs_approval_ids=[approval["id"]]).get(approval["id"], [])
    return ApprovalProgress(
        finance=ApprovalStatus(status="blocked", label="不适用（电商单审）"),
        customs=ApprovalStatus(
            status="approved" if view.approved else "pending", label=view.label, reason=view.reason
        ),
        status="created" if ids else "no_task" if approval else "waiting_customs",
        label="已生成任务" if ids else "待恢复开票任务" if approval else "等待海关审核",
        reason=""
        if ids
        else "当前审核没有对应的有效开票任务，请重新核实审核以恢复生成"
        if approval
        else view.reason,
        nextStep="tasks" if ids else "customs",
        taskIds=[str(value) for value in sorted(ids)],
    )
