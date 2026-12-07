"""按任务与原报关单展示进项发票归档事实，不查询数据库或改变任务完结规则。"""

from ..vo.capability import Capability
from ..vo.invoice_file_vo import TaskInvoiceFile, TaskInvoiceFiles
from .task_mapper import iso


def items(rows, task, lines, names, people):
    result = []
    for invoice in rows:
        matched = [line for line in lines if line["purchase_line_id"] in invoice["purchase_line_ids"]]
        if not matched:
            continue
        saved = invoice["files"].get(task["customs_declaration_id"])
        result.append(
            TaskInvoiceFile(
                invoiceId=str(invoice["invoice_id"]),
                invoiceNumber=invoice["invoice_no"],
                recordNumber=task["record_no"],
                orderNumbers=sorted(
                    {names["orders"].get(line["purchase_order_id"], "") for line in matched} - {""}
                ),
                uploaded=saved is not None,
                filename=saved["filename"] if saved else "",
                archivePath=saved["archive_path"] if saved else None,
                uploadedAt=iso(saved["created_at"]) if saved else None,
                uploadedBy=people.get(saved["uploaded_by"], saved["uploaded_by"]) if saved else "",
            )
        )
    return result


def section(rows, block=""):
    ordered = sorted(rows, key=lambda row: (row.recordNumber, row.invoiceNumber, row.invoiceId))
    pending = sum(not row.uploaded for row in ordered)
    reason = block or ("" if ordered else "暂无已通过比对的进项发票，请先完成发票比对")
    return TaskInvoiceFiles(
        items=ordered,
        pendingCount=pending,
        summary=f"{len(ordered) - pending} / {len(ordered)} 已归档"
        if ordered
        else "暂无已通过比对的进项发票",
        upload=Capability(allowed=not reason, reason=reason or "按发票号码识别并归档已通过比对的进项发票"),
    )


def merge(sections):
    rows = {}
    for value in sections:
        for row in value.items:
            key = (row.invoiceId, row.recordNumber)
            if key in rows:
                row = row.model_copy(
                    update={"orderNumbers": sorted(set(row.orderNumbers + rows[key].orderNumbers))}
                )
            rows[key] = row
    block = (
        ""
        if any(value.upload.allowed for value in sections)
        else next((value.upload.reason for value in sections), "暂无已通过比对的进项发票")
    )
    return section(list(rows.values()), block)
