"""补拉入口只读取得本地发票来源身份；不向调用方暴露原始票据正文。"""

from ..dao import header_dao, lemon_invoice_dao
from ..policy.invoice_status_policy import display_status


def read_lemon_attachment_source(connection, invoice_id):
    """只从当前原始票头取数字票种，绝不根据中文票种猜测外部编号。"""
    row = lemon_invoice_dao.attachment_source(connection, invoice_id)
    if (
        not row
        or row["source"] not in ("lemon_open2", "lemon_professional")
        or display_status(row) != "normal"
    ):
        return None
    payload = row.pop("payload")
    row["invoice_type"] = payload.get("InvoiceType") if isinstance(payload, dict) else None
    return row


def read_lemon_refresh_targets(connection, invoice_ids):
    fields = (
        "id",
        "source",
        "lemon_account",
        "external_id",
        "invoice_date",
        "invoice_no",
        "business_type",
        "current_version_id",
    )
    return [{key: row[key] for key in fields} for row in header_dao.by_ids(connection, invoice_ids)]
