"""按任务与原报关单展示进项发票归档事实，不查询数据库或改变任务完结规则。"""

from ..policy.followup_policy import amounts
from ..policy.task_policy import RECEIPT_LABELS, order_receipt
from ..vo.capability import Capability
from ..vo.invoice_file_vo import TaskInvoiceFile, TaskInvoiceFiles, TaskInvoiceOrder
from .task_mapper import expected_total, iso, text


def _record_number(task, names):
    if task.get("business_line") == "ecommerce":
        origin = names.get("logistics", {}).get(task["logistics_declaration_id"]) or {}
        return origin.get("declarationNo") or ""
    return task["record_no"] or ""


def items(rows, task, lines, names, people):
    result = []
    for invoice in rows:
        matched = [line for line in lines if line["purchase_line_id"] in invoice["purchase_line_ids"]]
        if not matched:
            continue
        key = task["customs_declaration_id"] or ("ecommerce", task["logistics_declaration_id"])
        saved = invoice["files"].get(key)
        result.append(
            TaskInvoiceFile(
                invoiceId=str(invoice["invoice_id"]),
                invoiceNumber=invoice["invoice_no"],
                recordNumber=_record_number(task, names),
                orderNumbers=sorted(
                    {names["orders"].get(line["purchase_order_id"], "") for line in matched} - {""}
                ),
                orderIds=sorted({str(line["purchase_order_id"]) for line in matched}),
                invoiceDate=invoice["invoice_date"].isoformat() if invoice["invoice_date"] else None,
                amount=text(invoice["amount"]) if invoice["amount"] is not None else None,
                currency=invoice["currency"] or "",
                uploaded=saved is not None,
                fileId=str(saved["id"]) if saved else None,
                taskId=str(task["id"]) if saved else None,
                filename=saved["filename"] if saved else "",
                archivePath=saved["archive_path"] if saved else None,
                uploadedAt=iso(saved["created_at"]) if saved else None,
                uploadedBy=people.get(saved["uploaded_by"], saved["uploaded_by"]) if saved else "",
            )
        )
    return result


def orders(task, lines, names):
    """保留全部子采购单；尚未匹配发票时也明确展示待关联，不按票号猜测采购归属。"""
    grouped = {}
    for line in lines:
        grouped.setdefault(line["purchase_order_id"], []).append(line)
    return [_order(task, order_id, own, names) for order_id, own in sorted(grouped.items())]


def _order(task, order_id, lines, names):
    status = order_receipt(lines)
    outstanding, _, _ = amounts(lines)
    return TaskInvoiceOrder(
        orderId=str(order_id),
        orderNumber=names["orders"].get(order_id, ""),
        recordNumber=_record_number(task, names),
        taskId=str(task["id"]),
        expectedAmount=expected_total(lines),
        receivedAmount=text(sum(line["received_amount"] for line in lines)),
        outstandingAmount=text(outstanding) if outstanding is not None else None,
        currency=task["currency"] or "",
        receiptStatus=status,
        receiptStatusLabel=RECEIPT_LABELS[status],
    )


def section(rows, block="", purchase_orders=()):
    ordered = sorted(rows, key=lambda row: (row.recordNumber, row.invoiceNumber, row.invoiceId))
    pending = sum(not row.uploaded for row in ordered)
    reason = block or ("" if ordered else "暂无已通过比对的进项发票，请先完成发票比对")
    return TaskInvoiceFiles(
        items=ordered,
        orders=[
            order.model_copy(
                update={
                    "invoices": [
                        row
                        for row in ordered
                        if order.orderId in row.orderIds and order.recordNumber == row.recordNumber
                    ]
                }
            )
            for order in sorted(
                purchase_orders, key=lambda order: (order.recordNumber, order.orderNumber, order.orderId)
            )
        ],
        pendingCount=pending,
        summary=f"{len(ordered) - pending} / {len(ordered)} 已归档"
        if ordered
        else "暂无已通过比对的进项发票",
        archiveStatus="unmatched" if not ordered else "missing" if pending else "ready",
        archiveStatusLabel="待比对关联" if not ordered else "待上传" if pending else "已关联发票文件已齐",
        upload=Capability(allowed=not reason, reason=reason or "按发票号码识别并归档已通过比对的进项发票"),
    )


def merge(sections):
    rows = {}
    purchase_orders = {}
    for value in sections:
        for order in value.orders:
            # 按原任务区分，避免同单分属不同任务时丢失其中一份收票金额。
            purchase_orders[(order.orderId, order.recordNumber, order.taskId)] = order
        for row in value.items:
            key = (row.invoiceId, row.recordNumber)
            if key in rows:
                row = row.model_copy(
                    update={
                        "orderNumbers": sorted(set(row.orderNumbers + rows[key].orderNumbers)),
                        "orderIds": sorted(set(row.orderIds + rows[key].orderIds)),
                    }
                )
            rows[key] = row
    block = (
        ""
        if any(value.upload.allowed for value in sections)
        else next((value.upload.reason for value in sections), "暂无已通过比对的进项发票")
    )
    return section(list(rows.values()), block, list(purchase_orders.values()))
