"""任务详情的批量只读装载；详情与供应商合并详情共用，不缓存跨请求业务状态。"""

from collections import defaultdict

from backend.modules.identity.public import actor_names
from backend.modules.review.public import ecommerce_finance_ids

from ..dao import (
    contract_job_dao,
    declaration_document_dao,
    document_dao,
    event_dao,
    notification_dao,
    notification_delivery_dao,
    signed_contract_dao,
    task_dao,
    task_line_dao,
)
from ..policy.delivery_policy import ACTIVE
from ..policy.document_policy import revoke_block
from .basis_guard import CHANGED, changed_task_ids
from .notification_guard import title_blocks
from .supplier_scope_reader import groups_for_tasks


def _revoke_blocks(connection, signed, lines, changed):
    """回签按子采购单共享：把详情之外的关联任务一并核对，避免按钮可点而撤销必定被拒绝。"""
    linked = task_dao.current_by_orders(connection, sorted(signed))
    loaded = {line["task_id"] for line in lines}
    others = sorted({task["id"] for tasks in linked.values() for task in tasks} - loaded)
    if others:
        changed = changed | changed_task_ids(connection, task_line_dao.by_tasks(connection, others))
    return {
        order_id: [
            (task["id"], revoke_block(task, signed[order_id], CHANGED if task["id"] in changed else ""))
            for task in tasks
        ]
        for order_id, tasks in linked.items()
    }


def read_details(connection, rows, *, invoice_files_reader):
    ids = [row["id"] for row in rows]
    lines = task_line_dao.by_tasks(connection, ids)
    documents = document_dao.by_tasks(connection, ids)
    own_lines, own_documents = defaultdict(list), defaultdict(list)
    for line in lines:
        own_lines[line["task_id"]].append(line)
    for doc in documents:
        own_documents[doc["task_id"]].append(doc)
    changed = changed_task_ids(connection, lines)
    notice_blocks = title_blocks(connection, rows)
    declarations = declaration_document_dao.by_declarations(
        connection, sorted({row["customs_declaration_id"] for row in rows if row["business_line"] == "trade"})
    )
    jobs = contract_job_dao.by_tasks(connection, ids)
    notifications = notification_dao.history_by_tasks(connection, ids)
    contacts = notification_dao.latest_sent_by_tasks(connection, ids)
    deliveries, blocked, scopes = notification_delivery_dao.detail_by_tasks(connection, ids, ACTIVE)
    events = event_dao.by_tasks(connection, ids)
    invoice_files = invoice_files_reader(
        connection,
        sorted({line["purchase_line_id"] for line in lines}),
        sorted({row["customs_declaration_id"] for row in rows if row["business_line"] == "trade"}),
        sorted({row["logistics_declaration_id"] for row in rows if row["business_line"] == "ecommerce"}),
    )
    people = actor_names(
        connection,
        [event["actor"] for history in events.values() for event in history]
        + [file["uploaded_by"] for invoice in invoice_files for file in invoice["files"].values()],
    )
    bindings = groups_for_tasks(connection, rows)
    approved = ecommerce_finance_ids(
        connection, {row["customs_approval_id"] for row in rows if row["business_line"] == "ecommerce"}
    )
    historical = {
        str(row["id"])
        for row in rows
        if row["business_line"] == "ecommerce" and row["customs_approval_id"] not in approved
    }
    signed = signed_contract_dao.by_orders(connection, sorted({line["purchase_order_id"] for line in lines}))
    revoke_blocks = _revoke_blocks(connection, signed, lines, changed)
    return {
        "historical": historical,
        "lines": lines,
        "documents": documents,
        "latest": {task_id: values[0] for task_id, values in notifications.items()},
        "signed": signed,
        "scopes": scopes,
        "tasks": {
            row["id"]: {
                "task": row,
                "historical": historical,
                "revoke_blocks": revoke_blocks,
                "lines": own_lines[row["id"]],
                "documents": own_documents[row["id"]],
                "basis_reason": "任务已被新审核版本替代"
                if row["status"] == "superseded"
                else CHANGED
                if row["id"] in changed
                else "",
                "notice_block": notice_blocks.get(row["id"], ""),
                "declaration_documents": declarations.get(row["customs_declaration_id"], {}),
                "contract_jobs": jobs.get(row["id"], {}),
                "notifications": notifications.get(row["id"], []),
                "contact": contacts.get(row["id"]),
                "deliveries": deliveries.get(row["id"], []),
                "delivery_blocked": row["id"] in blocked,
                "events": events.get(row["id"], []),
                "scopes": scopes.get(row["id"], []),
                "actor_names": people,
                "invoice_files": invoice_files,
                "binding": bindings.get(row["id"]),
            }
            for row in rows
        },
    }
