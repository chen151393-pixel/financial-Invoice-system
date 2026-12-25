"""按搜索范围批量读取电商审核进度与状态。"""

from datetime import UTC, datetime
from typing import get_args

from backend.modules.source.public import (
    customs_origins_by_number,
    ecommerce_review_purchase_line_ids,
    logistics_declarations_by_ids,
    purchase_lines,
)

from ..dao import customs_approval_dao, customs_receipt_dao, ecommerce_finance_dao
from ..dto.ecommerce_review_dto import EcommerceReviewFilter
from ..policy.customs_match_policy import auto_review, compare_logistics, difference_kinds
from ..policy.ecommerce_invoicing_policy import parent_number_reason
from ..vo.approval_progress_vo import ApprovalStatus
from .basis_reader import current_logistics
from .ecommerce_basis_service import finance_digest
from .ecommerce_review_reader import _progress
from .review_query_service import month_bounds_utc

BATCH_SIZE = 200


def _finance_states(connection, scope, current):
    saved = ecommerce_finance_dao.by_approvals(connection, list(current))
    if not saved:
        return saved, set()
    line_ids = ecommerce_review_purchase_line_ids(connection, scope, [current[key][1]["id"] for key in saved])
    sources = purchase_lines(connection, [line_id for ids in line_ids.values() for line_id in ids])
    changed = set()
    for key, finance in saved.items():
        _, head = current[key]
        ids = line_ids.get(head["id"], [])
        active = {line_id: sources[line_id] for line_id in ids if line_id in sources}
        if (
            not ids
            or len(active) != len(ids)
            or finance["purchase_sha256"] != finance_digest(key, head, active)
        ):
            changed.add(key)
    return saved, changed


def _batch(connection, scope, rows, task_reader, *, month):
    numbers = [row["declaration_no"] for row in rows]
    receipts = customs_receipt_dao.heads_by_numbers(connection, numbers)
    approvals = customs_approval_dao.for_receipts(connection, [head["id"] for head in receipts.values()])
    current = current_logistics(connection, [approval["id"] for approval in approvals])
    keys = {head["id"]: key for key, (_, head) in current.items()}
    finance, changed = _finance_states(connection, scope, current)
    outcomes = task_reader(connection, [], customs_approval_ids=list(current)) if current else {}
    origins = customs_origins_by_number(connection, numbers, logistics_scope=scope)
    sources = logistics_declarations_by_ids(
        connection,
        [row["id"] for row in rows if row["declaration_no"] in receipts],
        logistics_scope=scope,
        include_invoicing_issues=True,
    )
    lines = customs_receipt_dao.current_lines(connection, [head["id"] for head in receipts.values()])
    for row in rows:
        key = keys.get(row["id"])
        yield _row_status(
            row,
            receipts.get(row["declaration_no"]),
            origins[row["declaration_no"]],
            sources.get(row["id"]),
            lines,
            key=key,
            finance=finance.get(key),
            finance_changed=key in changed,
            outcome=outcomes.get(key, {}),
            month=month,
        )


def _row_status(row, receipt, origin, source, lines, *, key, finance, finance_changed, outcome, month):
    generated = row["has_purchase_lines"]
    statuses = {"all", "generated" if generated else "pending"}
    progress = _progress(
        ApprovalStatus(
            status="approved" if key else "pending",
            label="已通过" if key else "待审核" if receipt else "未导入回执",
        ),
        key,
        finance,
        outcome,
        title=row["customs_title"],
        missing=not receipt,
        has_orders=generated,
    )
    if key:
        statuses.add("customs_approved")
    if finance_changed:
        progress = progress.model_copy(
            update={
                "finance": ApprovalStatus(status="changed", label="待复核"),
                "status": "blocked",
                "label": "财务审核待复核",
                "reason": "财务审核后采购来源已变化，请核实",
                "nextStep": "details",
            }
        )
    elif finance:
        statuses.add("finance_approved")
        if month[0] <= finance["approved_at"] < month[1]:
            statuses.add("approved_this_month")
    if progress.status == "created":
        statuses.add("task_created")
    if progress.supplement:
        # 任务已在办理，不计入待审核；单独成项便于财务集中补审。
        statuses.add("finance_supplement")
    if progress.status == "waiting_finance":
        statuses.add("waiting_finance")
    if not key:
        statuses.add("waiting_customs")
    if "waiting_customs" in statuses or "waiting_finance" in statuses or finance_changed:
        statuses.add("waiting_review")

    anomaly = _comparison_status(row, receipt, origin, source, lines, statuses, key)
    if not anomaly and progress.status in ("blocked", "no_task", "rule_pending"):
        anomaly = progress.reason
    if not anomaly and not finance and source:
        # 与财务审核同一口径：尚未财务放行且缺自定义单号的单据提前列入异常，便于先请物流补号。
        anomaly = parent_number_reason(row["customs_title"], source["parentNumberIssues"])
    if anomaly:
        statuses.add("anomaly")
    return statuses, progress, anomaly


def _comparison_status(row, receipt, origin, source, lines, statuses, key):
    if origin["sourceSystem"] != "logistics" or origin["sourceId"] != row["id"]:
        return origin["sourceReason"] or "请核实报关单来源"
    if not receipt:
        return ""
    if not source or source["contentSha256"] != row["content_sha256"]:
        return "物流来源摘要尚未就绪"
    items = lines[receipt["id"]]
    status, _, result = compare_logistics([source], items)
    if difference_kinds(result)["unit_mismatch"]:
        statuses.add("unit_mismatch")
    auto_ok, reason = auto_review(status, result)
    if issues := source["invoicingIssues"]:
        return f"物流采购资料待补齐：{issues[0]}"
    if not key and auto_ok and items and source["lines"]:
        statuses.add("auto")
    return reason if status == "different" or (status == "matched" and not auto_ok) else ""


def review_status_page(connection, scope, rows, task_reader, query):
    """在后端按同一口径统计和分页，状态计数覆盖已提交查询条件的全部报关单。"""
    counts = dict.fromkeys(get_args(EcommerceReviewFilter), 0)
    matched = []
    month = month_bounds_utc(datetime.now(UTC))
    for offset in range(0, len(rows), BATCH_SIZE):
        batch = rows[offset : offset + BATCH_SIZE]
        for row, (statuses, progress, anomaly) in zip(
            batch, _batch(connection, scope, batch, task_reader, month=month), strict=True
        ):
            for status in statuses:
                counts[status] += 1
            if query.status in statuses:
                matched.append((row, progress, anomaly))
    pages = max(1, (len(matched) + query.pageSize - 1) // query.pageSize)
    page = min(query.page, pages)
    start = (page - 1) * query.pageSize
    return matched[start : start + query.pageSize], counts, page, pages
