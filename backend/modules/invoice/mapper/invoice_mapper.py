"""发票行 → 响应对象。"""

from datetime import UTC

from ..policy.invoice_status_policy import LABELS, NOTICES, display_status
from ..vo.invoice_vo import AmountSummary, InvoiceDetail, InvoiceLine, InvoiceList, InvoiceRow

SOURCE_LABELS = {
    "lemon_excel": "Excel导入",
    "lemon_open2": "柠檬云接口",
    "lemon_professional": "柠檬云专业版接口",
}


def text(value):
    return format(value, "f") if value is not None else None


def tax_rate(value):
    """0.13 → "13%"；免税、不征税等没有数值税率时为空。"""
    return f"{format((value * 100).normalize(), 'f')}%" if value is not None else None


def row(header, line_count):
    status = display_status(header)
    return InvoiceRow(
        id=str(header["id"]),
        number=header["invoice_no"],
        date=header["invoice_date"].isoformat() if header["invoice_date"] else None,
        seller=header["seller_name"],
        sellerTaxNo=header["seller_tax_no"],
        buyerTitle=header["buyer_title"],
        type=header["invoice_type"],
        businessType=header["business_type"],
        status=LABELS[status],
        sourceStatus=header["status"],
        displayStatus=status,
        statusNotice=NOTICES.get(status),
        currency=header["currency"],
        net=text(header["amount_excluding_tax"]),
        tax=text(header["tax_amount"]),
        gross=text(header["amount_including_tax"]),
        lineCount=line_count,
        importedAt=header["imported_at"].replace(tzinfo=UTC).isoformat(),
        source=SOURCE_LABELS.get(header["source"], header["source"]),
    )


def line(item):
    return InvoiceLine(
        id=str(item["id"]),
        number=item["line_no"],
        item=item["item_name"],
        specification=item["specification"],
        unit=item["unit"],
        quantity=text(item["quantity"]),
        unitPrice=text(item["unit_price"]),
        net=text(item["amount_excluding_tax"]),
        taxRate=tax_rate(item["tax_rate"]),
        tax=text(item["tax_amount"]),
        gross=text(item["amount_including_tax"]),
    )


def detail(header, item_rows):
    return InvoiceDetail(
        **row(header, len(item_rows)).model_dump(),
        detailStatusLabel={
            "complete": "商品明细已齐备",
            "pending": "商品明细待补齐，暂不生成逐行匹配建议",
            "failed": "商品明细待核实，暂不生成逐行匹配建议",
        }.get(header["detail_status"], "商品明细状态待核实"),
        invoiceCode=header["invoice_code"],
        buyer=header["buyer_name"],
        buyerTaxNo=header["buyer_tax_no"],
        remark=header["remark"],
        lines=[line(item) for item in item_rows],
    )


def invoice_list(query, total, amounts, rows):
    """列表分页结果；进项发票列表与按匹配状态筛选的列表共用同一结构。"""
    return InvoiceList(
        total=total,
        page=query.page,
        pageSize=query.page_size,
        hasPrevious=query.page > 1,
        hasNext=query.page * query.page_size < total,
        rows=[row(header, header["line_count"]) for header in rows],
        amounts=[
            AmountSummary(
                currency=item["currency"],
                count=item["count"],
                net=text(item["net"]),
                tax=text(item["tax"]),
                gross=text(item["gross"]),
            )
            for item in amounts
        ],
    )
