"""电商子采购合同的需方、日期与明细口径；只做字段组装，不读数据库。

需方名称来自实际采购抬头，地址、经办人和电话使用电商统一的合同资料。
电商没有 NS 母采购单，合同的供方地址、联系方式与供方代码按空值输出。
"""

import re
from calendar import monthrange
from datetime import date
from decimal import Decimal

from backend.core.errors import ApiError

from .contract_excel_policy import amount_upper
from .contract_line_policy import money

BUYER_CONTACT = {
    "buyerAddress": "上海市普陀区桃浦镇真南路 1199 弄-8 号楼（T8）-18 层",
    "buyerContact": "陈慧莉",
    "buyerPhone": "15121103364",
    "buyerFax": "",
}

# 原 PO 的 YYYYMMDD 在字母前缀之后，后面可紧随流水号。
PO_DATE = re.compile(r"^PO[A-Z]*[-_ ]?(20[0-9]{6})", re.IGNORECASE)


def purchase_order_number(source):
    """物流的人工 PO 编号优先，兼容直接在采购订单号中保存 PO 的历史来源。"""
    custom = (source.get("custom_order_no") or "").strip()
    if custom.upper().startswith("PO"):
        return custom
    return (source.get("purchase_order_no") or "").strip()


def signing_date(order_no):
    """从原始 PO 号提取签订日期，无法提取时返回空字符串。"""
    match = PO_DATE.search(order_no or "")
    if not match:
        return ""
    try:
        return date.fromisoformat(match.group(1)).isoformat()
    except ValueError:
        return ""


def _delivery_date(signed):
    if not signed:
        return "", ""
    day = date.fromisoformat(signed)
    year = day.year + (day.month == 12)
    month = day.month % 12 + 1
    due = date(year, month, min(day.day, monthrange(year, month)[1]))
    return due.isoformat(), "星期" + "一二三四五六日"[due.weekday()]


def _decimal(value, field):
    if value is None or value == "":
        raise ApiError(409, f"电商合同明细缺少{field}，未生成合同")
    parsed = Decimal(value)
    if not parsed.is_finite() or parsed.copy_abs() >= Decimal("1e13"):
        raise ApiError(409, f"电商合同明细{field}超出支持范围，未生成合同")
    return parsed


def items(lines, *, merge=True, trace=False):
    """一张合同内同报关品名、采购单位合计。单价仅展示，不反推含税金额。"""
    grouped = {}
    for index, line in enumerate(lines):
        quantity = _decimal(line.get("quantity"), "数量")
        amount = _decimal(line.get("amount"), "金额")
        if quantity <= 0:
            raise ApiError(409, "电商合同明细数量必须为正数，未生成合同")
        unit_price = _decimal(line.get("unit_price"), "单价")
        name = (line.get("declaration_name") or line.get("item_name") or "").strip()
        unit = (line.get("unit") or "").strip()
        if not name:
            raise ApiError(409, "电商合同明细缺少产品名称，未生成合同")
        if not unit:
            raise ApiError(409, "电商合同明细缺少单位，未生成合同")
        key = (name, unit, None if merge else index)
        row = grouped.setdefault(key, {"quantity": Decimal(0), "amount": Decimal(0), "specs": set()})
        row["quantity"] += quantity
        row["amount"] += amount
        row["specs"].add(line.get("specification") or "")
        row["price"] = unit_price
        if trace:
            row.setdefault("sources", []).append(
                {
                    "id": str(line["id"]),
                    "lineNo": line["line_no"] or "",
                    "packingLineId": line["source_line_key"],
                    "purchaseOrderNo": line.get("source_po") or "",
                    "sku": line["item_code"] or "",
                    "quantity": format(quantity.normalize(), "f"),
                    "unit": unit,
                    "unitPrice": format(unit_price.normalize(), "f"),
                    "amount": format(amount.normalize(), "f"),
                }
            )
    result = []
    for (name, unit, _), row in grouped.items():
        quantity, amount = row["quantity"], row["amount"]
        price = amount / quantity if merge else row["price"]
        result.append(
            {
                "number": str(len(result) + 1),
                "declareName": name,
                "specification": next(iter(row["specs"])) if len(row["specs"]) == 1 else "",
                "packaging": "",
                "quantity": format(quantity.normalize(), "f"),
                "unit": unit,
                "unitPrice": money(price),
                "amount": money(amount),
                **({"sources": row["sources"]} if trace else {}),
            }
        )
    if not result:
        raise ApiError(409, "电商子采购单没有有效明细，未生成合同")
    return result


def contract_items(head, lines, *, trace=False):
    """历史 PO 合同按原行、原单价重现。"""
    return items(lines, merge=not head.get("ns_internal_id", "").startswith("ecom:"), trace=trace)


def buyer_title(head):
    return (head.get("customs_title") or head.get("company_name") or "").strip()


def view(head, lines, export_contract_no):
    """组装 subpo_contract.xlsx 填充字段；缺需方或采购单号时拒绝生成。"""
    buyer = buyer_title(head)
    if not buyer:
        raise ApiError(409, "电商采购抬头缺失，未生成合同")
    order_no = (head.get("order_no") or "").strip()
    if not order_no:
        raise ApiError(409, "电商子采购单号缺失，未生成合同")
    if not export_contract_no:
        raise ApiError(409, "已审核海关回执缺少出口合同号，未生成采购合同")
    if any(not line.get("source_po") for line in lines):
        raise ApiError(409, "电商合同明细缺少原始 PO 号，请核实物流箱单来源")
    purchase_orders = list(dict.fromkeys(line["source_po"] for line in lines))
    rows = contract_items(head, lines)
    total = sum((Decimal(row["amount"]) for row in rows), Decimal(0))
    dates = {signing_date(po) for po in purchase_orders}
    signed = next(iter(dates)) if len(dates) == 1 else ""
    due, week = _delivery_date(signed)
    return {
        "company": buyer,
        "soNum": export_contract_no,
        "purchaseNumber": "、".join(purchase_orders),
        "totalAmount": money(total),
        "totalAmountChinese": amount_upper(total),
        "duedate": due,
        "week": week,
        "vendorNum": head.get("supplier_name") or "",
        "Address": "",
        "contacts": "",
        "phone": "",
        "fax": "",
        "trandate": signed,
        **BUYER_CONTACT,
        "itemArr": rows,
    }
