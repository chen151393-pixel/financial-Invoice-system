"""报关资料、回签合同与资料齐全情况的展示转换，不读取数据库。"""

from ..policy.document_policy import (
    DECLARATION_DOCUMENT_LABELS,
    linked_revoke_block,
    missing_documents,
    revoke_block,
)
from ..vo.capability import Capability
from ..vo.task_vo import ArchivedFile, DeclarationDocument, SignedContract, TaskCompletion
from .task_mapper import iso

INVOICE_FILE = "进项发票文件"
STATUS = {"pending": "待下载", "archived": "已保存到共享盘", "failed": "下载失败"}


def declaration_documents(rows, task, unavailable):
    """rows：{资料类型: 记录}；没有记录（本功能上线前的任务）显示为未登记，可人工下载。"""
    superseded = task["status"] == "superseded"
    result = []
    for doc_type, label in DECLARATION_DOCUMENT_LABELS.items():
        row = rows.get(doc_type)
        status = row["status"] if row else "unregistered"
        block = "任务已被新审核版本替代" if superseded else unavailable
        result.append(
            DeclarationDocument(
                taskId=str(task["id"]),
                recordNumber=task["record_no"] or "",
                type=doc_type,
                label=label,
                status=status,
                statusLabel=STATUS.get(status, "尚未登记下载"),
                files=[
                    ArchivedFile(filename=f["filename"], path=f["path"])
                    for f in (row or {}).get("files") or []
                ],
                error=(row["error_message"] or "") if row and status != "archived" else "",
                attempts=row["attempts"] if row else 0,
                archivedAt=iso(row["archived_at"]) if row else None,
                retry=Capability(
                    allowed=not block,
                    reason=block
                    or (
                        "重新从 NS 下载；内容不同时不覆盖已归档文件"
                        if status == "archived"
                        else "从 NS 下载并保存到共享盘"
                    ),
                ),
            )
        )
    return result


def signed_contracts(order_ids, rows, names, task, basis_reason, linked):
    """linked：{子采购单 ID: [(关联任务 ID, 不能撤销的原因)]}，与撤销接口使用同一规则。"""
    result = []
    for order_id in order_ids:
        row = rows.get(order_id)
        block = revoke_block(task, row, basis_reason) or linked_revoke_block(
            task["id"], linked.get(order_id, [])
        )
        result.append(
            SignedContract(
                taskId=str(task["id"]),
                contractId=str(row["id"]) if row else None,
                revoke=Capability(allowed=not block, reason=block or "撤销登记并保留共享盘原件"),
                orderId=str(order_id),
                orderNumber=names["orders"].get(order_id) or "",
                uploaded=row is not None,
                filename=row["filename"] if row else "",
                archivePath=row["archive_path"] if row else None,
                uploadedAt=iso(row["created_at"]) if row else None,
                uploadedBy=row["uploaded_by"] if row else "",
            )
        )
    return result


def completion(
    order_ids, documents, declaration_rows, signed_rows, business_line="trade", *, invoice_files=None
):
    archived = {int(doc.orderId) for doc in documents if doc.status == "ready"}
    result = completion_of(order_ids, archived, declaration_rows, signed_rows, business_line)
    return with_reminders(result, invoice_file_reminders(invoice_files))


def with_reminders(result, reminders):
    """把只提醒补传的资料写入说明；详情与开票跟进列表共用同一文案，ready 与 missing 不变。"""
    if not reminders:
        return result
    condition = f"；发票收齐且{'、'.join(result.missing)}到齐后任务完结" if result.missing else ""
    return result.model_copy(
        update={
            "reminders": reminders,
            "reason": f"尚缺：{'、'.join(result.missing + reminders)}{condition}",
        }
    )


def invoice_file_reminders(invoice_files):
    """已比对通过但原文件未归档时提醒补传；只作展示，不进入 missing，不影响自动完结。"""
    if invoice_files is not None and invoice_files.archiveStatus == "missing":
        return [INVOICE_FILE]
    return []


def completion_of(order_ids, archived, declaration_rows, signed_rows, business_line="trade"):
    """archived：已归档子采购合同的子采购单 ID 集合；详情页与采购任务台共用同一口径。"""
    missing = missing_documents(order_ids, archived, declaration_rows, signed_rows, business_line)
    return TaskCompletion(
        ready=not missing,
        missing=missing,
        reason="资料已全部归档"
        if not missing
        else f"尚缺：{'、'.join(missing)}；发票收齐且资料到齐后任务完结",
    )
