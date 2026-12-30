"""按有效比对分配读取进项发票及其文件归档事实，不包含 NS 报关发票。"""

from backend.modules.invoice.public import read_invoices

from ..dao import allocation_dao, invoice_file_dao
from ..policy.invoice_file_policy import CANCELLED


def invoice_file_scope(connection, purchase_line_ids, declaration_ids, logistics_ids=()):
    pairs = allocation_dao.valid_invoices_for_lines(connection, purchase_line_ids)
    if not pairs or not (declaration_ids or logistics_ids):
        return []
    files = {}
    for row in invoice_file_dao.by_scope(connection, list(pairs), declaration_ids, logistics_ids):
        key = row["customs_declaration_id"] or ("ecommerce", row["logistics_declaration_id"])
        files.setdefault(row["invoice_id"], {})[key] = row
    return [
        {
            "invoice_id": invoice["id"],
            "invoice_no": invoice["invoice_no"],
            "invoice_date": invoice["invoice_date"],
            "amount": invoice["amount_including_tax"],
            "currency": invoice["currency"],
            "purchase_line_ids": pairs[invoice["id"]],
            "files": files.get(invoice["id"], {}),
        }
        for invoice in read_invoices(connection, sorted(pairs))
        if invoice["status"] not in CANCELLED
    ]
