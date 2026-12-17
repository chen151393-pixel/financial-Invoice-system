"""官方票头转换为 invoice 当前投影；人民币来源规则与 Excel 一致。"""

from backend.core.names import normalize_name

from ..entity import headers
from .import_mapper import checked, invoice_key, json_safe, payload_digest
from .lemon_detail_mapper import item_values

HEADER_FIELDS = {
    "InvoiceId",
    "InvoiceCategory",
    "InvoiceType",
    "InvoiceTypeText",
    "Code",
    "Number",
    "InvoiceDate",
    "InvoiceDateText",
    "Name",
    "TaxpayerNumber",
    "IsInvalid",
    "BusinessType",
    "BusinessTypeText",
    "Amount",
    "Tax",
    "AdValoremTaxTotals",
    "Note",
}
DETAIL_FIELDS = {
    "invoiceId",
    "invoiceType",
    "number",
    "code",
    "invoiceDate",
    "amount",
    "tax",
    "name",
    "isInvalid",
    "businessType",
    "note",
}
ENTRY_FIELDS = {"name", "model", "unit", "quality", "amount", "tax", "taxRate"}


def raw_payload(raw):
    """保留已校验的身份、金额和原始税率；明细缺失与返回空明细含义不同。"""
    payload = {key: value for key, value in raw.items() if key in HEADER_FIELDS}
    if "Detail" in raw:
        detail = raw["Detail"]
        payload["Detail"] = {
            **{key: value for key, value in detail.items() if key in DETAIL_FIELDS},
            "invoiceEntries": [
                {key: value for key, value in entry.items() if key in ENTRY_FIELDS}
                for entry in detail["invoiceEntries"]
            ],
        }
    return json_safe(payload)


def prepare(raw, values, account, detail_rows=(), detail_status="pending", account_name=""):
    seller = raw.get("Name") or None
    # 上游进项票不含购买方；进项票属于账套所属公司，按柠檬云账套名称填写（用户 2026-10-29 确认）。
    buyer = account_name.strip()[:255] or None
    header = {
        "source": "lemon_professional" if account.startswith("professional:") else "lemon_open2",
        "lemon_account": account,
        "external_id": str(raw["InvoiceId"]),
        "invoice_code": raw.get("Code") or None,
        "invoice_no": raw["Number"],
        "invoice_key": invoice_key(raw.get("Code"), raw["Number"]),
        "invoice_date": values["date"],
        "invoice_type": raw.get("InvoiceTypeText"),
        "business_type": values["business"],
        "status": values["status"],
        "seller_name": seller,
        "seller_name_normalized": normalize_name(seller)[:255] or None,
        "seller_tax_no": raw.get("TaxpayerNumber"),
        "buyer_name": buyer,
        "buyer_name_normalized": normalize_name(buyer)[:255] or None,
        "buyer_tax_no": None,
        "currency": "CNY",
        "amount_excluding_tax": values["net"],
        "tax_amount": values["tax"],
        "amount_including_tax": values["gross"],
        "remark": raw.get("Note"),
        "detail_status": detail_status,
    }
    checked(headers, header, raw["Number"])
    payload = raw_payload(raw)
    return {
        "header": header,
        "rows": item_values(detail_rows, raw["Number"]),
        "key": header["invoice_key"],
        "payload": payload,
        "digest": payload_digest(payload),
    }
