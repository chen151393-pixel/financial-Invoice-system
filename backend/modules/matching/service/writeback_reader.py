"""提供整票审核快照；不在任务模块复写匹配完整性规则。"""

from backend.modules.invoice.public import read_invoices
from backend.modules.review.public import current_bases, ecommerce_finance_ids
from backend.modules.source.public import unit_names, writeback_context

from ..dao import allocation_dao
from ..policy.writeback_readiness import assess


def read_writeback_snapshot(connection, invoice_id, *, tail_limit):
    """tail_limit：电商票面尾差上限，由调用方按配置传入；同一环境的各入口须使用同一值。"""
    invoices = read_invoices(connection, [invoice_id])
    rows = allocation_dao.by_invoices(connection, [invoice_id])
    line_ids = sorted({row["purchase_line_id"] for row in rows if row["status"] == "confirmed"})
    bases = current_bases(connection, line_ids)
    ids = {b["customs_approval_id"] for b in bases.values() if b.get("customs_approval_id")}
    approved = ecommerce_finance_ids(connection, ids) if ids else set()
    contexts = writeback_context(connection, line_ids)
    for key, source in contexts.items():
        if source.get("business_line") == "ecommerce":
            source["finance_approved"] = bases.get(key, {}).get("customs_approval_id") in approved
    lines = {row.get("business_line", "trade") for row in contexts.values()}
    result = assess(
        invoices[0] if invoices else None,
        rows,
        bases,
        contexts,
        unit_names(connection),
        tail_limit=tail_limit,
    )
    result["businessLine"] = next(iter(lines)) if len(lines) == 1 else "mixed" if lines else None
    return result


def writeback_invoice_ids(connection, after_id=0, limit=25):
    return allocation_dao.confirmed_invoice_ids(connection, after_id, limit)
