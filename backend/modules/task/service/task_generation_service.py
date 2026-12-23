"""按全局依据生成任务后继；相同依据复用，任何完成状态的任务都可以换版。"""

from collections import defaultdict
from datetime import datetime, timezone

from backend.core.errors import ApiError
from backend.modules.review.public import ApprovedLine

from ..dao import (
    contract_job_dao,
    declaration_document_dao,
    event_dao,
    supplier_owner_dao,
    task_dao,
    task_line_dao,
    task_owner_dao,
)
from ..policy.task_policy import group_key
from .supplier_owner_reader import china_today
from .supplier_scope_reader import notify_for_suppliers
from .task_status_service import change_status


def on_review_approved(connection, event):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    incoming = {line.purchase_line_id: line for line in event.lines}
    active = {
        line["purchase_line_id"]: line
        for line in task_line_dao.active_by_purchase_lines(connection, list(incoming))
    }
    changed_tasks = sorted(
        {
            old["task_id"]
            for key, old in active.items()
            if old["purchase_basis_id"] != incoming[key].purchase_basis_id
        }
    )
    previous = {t["id"]: t for t in task_dao.by_ids(connection, changed_tasks, lock=True)}
    replacements = {
        key: line for key, line in incoming.items() if key not in active or active[key]["task_id"] in previous
    }
    for old in task_line_dao.by_tasks(connection, changed_tasks):
        key = old["purchase_line_id"]
        if key not in replacements:
            task = previous[old["task_id"]]
            replacements[key] = ApprovedLine(
                review_line_id=old["review_line_id"],
                purchase_order_id=old["purchase_order_id"],
                purchase_line_id=key,
                supplier_id=task["supplier_id"],
                company_id=task["company_id"],
                order_no="",
                currency=task["currency"],
                quantity=old["expected_quantity"],
                unit=old["unit"],
                amount=old["expected_amount"],
                purchase_basis_id=old["purchase_basis_id"],
            )
    for task in previous.values():
        change_status(connection, task, "superseded", event.approved_by, "开票依据换版，生成后继任务", now)
    task_line_dao.supersede(connection, changed_tasks, now)
    # 供应商档案关闭通知的，不生成开票任务（2026-10-23 业务确认，只影响之后的审核）
    notified = notify_for_suppliers(connection, {line.supplier_id for line in replacements.values()})
    groups = {}
    for line in replacements.values():
        if not notified[line.supplier_id]:
            continue
        key = group_key(line.supplier_id, line.company_id, line.currency, line.purchase_order_id)
        groups.setdefault(key, []).append(line)
    for key, lines in groups.items():
        _create(connection, event, key, lines, now, changed_tasks)
    if groups:
        # 报关单、销售合同、发票按报关单各下载一份，由后台队列处理；已有记录（含已归档）不重复登记
        declaration_document_dao.ensure(
            connection,
            event.customs_declaration_id,
            event.ns_account,
            event.record_no,
            event.approved_by,
            now,
        )
    for task_id in sorted({old["task_id"] for key, old in active.items() if key not in replacements}):
        task = task_dao.get(connection, task_id)
        event_dao.append(
            connection,
            {
                "task_id": task_id,
                "from_status": task["status"],
                "to_status": task["status"],
                "reason": f"相同开票依据关联 {event.record_no or '报关单'} 第 {event.revision} 版审核，未增加应开额度",
                "actor": event.approved_by,
                "event_type": "evidence_linked",
                "details": {"reviewId": event.review_id, "recordNumber": event.record_no},
            },
            now,
        )


def _create(connection, event, key, lines, now, predecessors):
    first = lines[0]
    task_id = task_dao.insert_task(
        connection,
        {
            "review_id": event.review_id,
            # 现行事件仅由 NS 采购双审放行产生，不从页面或供应商名称推断归属。
            "business_line": "trade",
            "predecessor_task_ids": predecessors,
            "review_revision": event.revision,
            "ns_account": event.ns_account,
            "customs_declaration_id": event.customs_declaration_id,
            "record_no": event.record_no,
            "supplier_id": first.supplier_id,
            "company_id": first.company_id,
            "currency": first.currency,
            "group_key": key,
            "status": "documents_pending",
        },
        now,
    )
    task_line_dao.insert_lines(
        connection,
        [
            {
                "task_id": task_id,
                "review_line_id": line.review_line_id,
                "purchase_basis_id": line.purchase_basis_id,
                "purchase_order_id": line.purchase_order_id,
                "purchase_line_id": line.purchase_line_id,
                "expected_quantity": line.quantity,
                "unit": line.unit,
                "expected_amount": line.amount,
                "status": "open",
            }
            for line in lines
        ],
        now,
    )
    owner = supplier_owner_dao.effective(connection, first.supplier_id, china_today(now))
    event_dao.append(
        connection,
        {
            "task_id": task_id,
            "from_status": None,
            "to_status": "documents_pending",
            "reason": f"海关及财务审核通过（{event.record_no or '报关单'} 第 {event.revision} 版）",
            "actor": event.approved_by,
            "details": {"owner": task_owner_dao.snapshot(owner)},
        },
        now,
    )
    contract_job_dao.enqueue(
        connection, task_id, [line.purchase_order_id for line in lines], event.approved_by, now
    )
    return task_id


def on_ecommerce_invoicing_ready(connection, event):
    """电商海关、财务依次通过后生成电商开票任务。

    电商使用明确的海关审核、物流来源及环境引用，不占用外贸审核与 NS 字段。
    """
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if not event.lines:
        raise ApiError(409, "电商子采购单没有开票明细，未生成任务")
    groups = defaultdict(list)
    for line in event.lines:
        groups[line.purchase_order_id].append(line)
    for lines in groups.values():
        _ecommerce_task(connection, event, lines, now)


def _restore_basis(connection, task, row, basis_id, actor, now):
    if row["status"] != "open" or any(
        row[k]
        for k in (
            "received_quantity",
            "received_amount",
            "pending_quantity",
            "pending_amount",
            "requires_review",
            "closure_event_id",
        )
    ):
        raise ApiError(409, "已有收票或待复核记录，请先核实，不能补写开票依据")
    task_line_dao.link_basis(connection, row["id"], basis_id, now)
    event_dao.append(
        connection,
        {
            "task_id": task["id"],
            "task_line_id": row["id"],
            "event_type": "evidence_linked",
            "from_status": task["status"],
            "to_status": task["status"],
            "reason": "核实原海关审核及物流来源后补齐电商开票依据",
            "actor": actor,
            "details": {"purchaseBasisId": basis_id},
        },
        now,
    )


def _ecommerce_task(connection, event, lines, now):
    first = lines[0]
    expected = {line.purchase_line_id: line for line in lines}
    active = task_line_dao.active_by_purchase_lines(connection, list(expected))
    predecessors = []
    if active:
        tasks = task_dao.by_ids(connection, sorted({row["task_id"] for row in active}), lock=True)
        active = task_line_dao.active_by_purchase_lines(connection, list(expected), lock=True)
        if all(task["customs_approval_id"] == event.approval_id for task in tasks):
            return _reuse_ecommerce(connection, event, tasks, active, expected, first, now)
        # 回执或物流更正后重新双审：旧任务连同通知与收票历史保留为已替代，按新依据生成后继任务。
        predecessors = _supersede_ecommerce(connection, event, tasks, first, now)
    return _insert_ecommerce(connection, event, lines, now, predecessors)


def _reuse_ecommerce(connection, event, tasks, active, expected, first, now):
    """同一海关审核版本的重复放行：只复用完全一致的任务，必要时补齐历史依据。"""
    if len(tasks) != 1 or set(expected) != {row["purchase_line_id"] for row in active}:
        raise ApiError(409, "电商子采购任务不完整，请核实后恢复")
    task = tasks[0]
    if (
        task["business_line"] != "ecommerce"
        or task["logistics_declaration_id"] != event.logistics_declaration_id
        or task["source_scope"] != event.source_scope
        or task["status"] == "superseded"
        or task["supplier_id"] != first.supplier_id
        or task["company_id"] != first.company_id
        or task["currency"] != first.currency
    ):
        raise ApiError(409, "已有电商任务依据已变化，请核实任务版本，不能重复生成")
    for row in active:
        line = expected[row["purchase_line_id"]]
        if (row["expected_quantity"], row["unit"], row["expected_amount"]) != (
            line.quantity,
            line.unit,
            line.amount,
        ):
            raise ApiError(409, "已有电商任务开票明细与当前来源不一致，请核实")
        if row["purchase_order_id"] != first.purchase_order_id or row["purchase_basis_id"] not in (
            None,
            line.purchase_basis_id,
        ):
            raise ApiError(409, "已有电商任务关联其他开票依据，请核实")
        if row["purchase_basis_id"] is None:
            _restore_basis(connection, task, row, line.purchase_basis_id, event.approved_by, now)
    return task["id"]


def _supersede_ecommerce(connection, event, tasks, first, now):
    """仅替代同一物流报关单、环境和供应商的旧版任务，不跨单或跨主体承接。"""
    if any(
        task["business_line"] != "ecommerce"
        or task["logistics_declaration_id"] != event.logistics_declaration_id
        or task["source_scope"] != event.source_scope
        or task["supplier_id"] != first.supplier_id
        or task["status"] == "superseded"
        for task in tasks
    ):
        raise ApiError(409, "已有电商任务与更正后的来源归属不一致，请核实后处理")
    for task in tasks:
        change_status(
            connection,
            task,
            "superseded",
            event.approved_by,
            f"电商海关回执或物流来源更正（{event.declaration_no}），重新双审后生成后继任务",
            now,
        )
    ids = [task["id"] for task in tasks]
    task_line_dao.supersede(connection, ids, now)
    return ids


def _insert_ecommerce(connection, event, lines, now, predecessors):
    first = lines[0]
    previous = task_dao.by_ids(connection, predecessors) if predecessors else []
    key = f"ecommerce:{first.purchase_order_id}"
    task_id = task_dao.insert_task(
        connection,
        {
            "customs_approval_id": event.approval_id,
            "business_line": "ecommerce",
            "predecessor_task_ids": predecessors,
            "source_scope": event.source_scope,
            "logistics_declaration_id": event.logistics_declaration_id,
            "record_no": None,
            "supplier_id": first.supplier_id,
            "company_id": first.company_id,
            "currency": first.currency,
            "group_key": key,
            # 电商合同不落共享盘，随通知实时生成：生成任务即可通知，不进入待保存子采购合同
            "status": "notify_pending",
            "review_revision": max((task["review_revision"] for task in previous), default=0) + 1,
        },
        now,
    )
    task_line_dao.insert_lines(
        connection,
        [
            {
                "task_id": task_id,
                "review_line_id": None,
                "purchase_basis_id": line.purchase_basis_id,
                "purchase_order_id": line.purchase_order_id,
                "purchase_line_id": line.purchase_line_id,
                "expected_quantity": line.quantity,
                "unit": line.unit,
                "expected_amount": line.amount,
                "status": "open",
            }
            for line in lines
        ],
        now,
    )
    day = china_today(now)
    owner = supplier_owner_dao.effective(connection, first.supplier_id, day, event.purchase_title)
    if owner is None:
        owner = supplier_owner_dao.effective(connection, first.supplier_id, day)
    event_dao.append(
        connection,
        {
            "task_id": task_id,
            "from_status": None,
            "to_status": "notify_pending",
            "reason": (
                f"电商来源更正后重新双审（{event.declaration_no}），生成后继任务；需按新合同重新通知供应商"
                if predecessors
                else f"电商海关及财务审核通过（{event.declaration_no}），生成开票任务；合同随通知生成"
            ),
            "actor": event.approved_by,
            "details": {
                "logisticsDeclarationId": event.logistics_declaration_id,
                "predecessorTaskIds": predecessors,
                "owner": task_owner_dao.snapshot(owner),
            },
        },
        now,
    )
    return task_id
