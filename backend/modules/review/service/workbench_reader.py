"""财务核对工作台状态：复用审核摘要、出库准入和全局依据待复核规则。"""

from backend.modules.source.public import (
    admission_issues,
    customs_origins_by_number,
    ecommerce_workbench_heads,
)

from ..dao import customs_approval_dao, purchase_basis_dao, review_record_dao
from ..policy.review_policy import CHANGED_WARNING, status
from ..vo.approval_progress_vo import ApprovalStatus
from .ecommerce_review_reader import _progress


def ecommerce_pending_reviews(connection, scope, task_approvals, task_reader):
    """复用电商核对的 waiting_finance 口径，仅对尚无财审的当前版本核实唯一归属。"""
    heads = {row["id"]: row for row in ecommerce_workbench_heads(connection, scope)}
    numbers = sorted({row["declaration_no"] for row in heads.values()})
    pending = []
    for start in range(0, len(numbers), 500):
        approvals = customs_approval_dao.awaiting_finance(connection, numbers[start : start + 500])
        candidates = [
            row
            for row in approvals
            if (head := heads.get(row["customs_declaration_id"]))
            and head["declaration_no"] == row["declaration_no"]
            and head["content_sha256"] == row["source_sha256"]
        ]
        if not candidates:
            continue
        origins = customs_origins_by_number(
            connection, [row["declaration_no"] for row in candidates], logistics_scope=scope
        )
        # 只有历史单审可能在没有财审记录时已有开票任务。
        legacy = [row["id"] for row in candidates if row["id"] in task_approvals]
        outcomes = task_reader(connection, [], customs_approval_ids=legacy) if legacy else {}
        for row in candidates:
            head = heads[row["customs_declaration_id"]]
            origin = origins.get(row["declaration_no"], {})
            if origin.get("sourceSystem") != "logistics" or origin["sourceId"] != head["id"]:
                continue
            # 已确认有采购、海关已通过且未财审。仅历史任务需进一步判断是否已完成单审。
            if row["id"] not in outcomes:
                pending.append(row)
                continue
            progress = _progress(
                ApprovalStatus(status="approved", label="已通过"),
                row["id"],
                None,
                outcomes[row["id"]],
                title=head["customs_title"],
            )
            if progress.status == "waiting_finance":
                pending.append(row)
    return pending


def review_approval_times(connection, review_ids):
    """只读门面：返回指定财务审核记录的 UTC 通过时间，包括历史版本。"""
    return review_record_dao.approval_times(connection, review_ids)


def workbench_reviews(connection, declarations):
    """待财务核对的报关单；已审核通过和未出库的不进入待办。"""
    active = review_record_dao.active_by_declarations(connection, [row["id"] for row in declarations])
    required = purchase_basis_dao.required_declarations(connection, [row["id"] for row in active.values()])
    result = []
    for row in declarations:
        record = active.get(row["id"])
        admission = admission_issues(row["declaration_no"], row["order_count"])
        state, changed = status(
            row["content_sha256"], admission, record, bool(record) and record["id"] in required
        )
        if state != "pending":
            continue
        result.append(
            {
                **row,
                "review_state": state,
                # 已审核后来源变化、需重新审核
                "changed": changed,
                "reason": CHANGED_WARNING if changed else "核对报关与关联子采购后，整单审核",
            }
        )
    return result
