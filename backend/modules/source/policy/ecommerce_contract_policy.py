"""电商子采购合同的需方档案与明细口径；只做字段组装，不读数据库。

电商没有 NS 母采购单，合同的供方地址、联系方式与供方代码没有来源，按空值输出；
需方（采购抬头）信息集中在此处维护，补录后无需改动生成流程。
"""

import re
from datetime import date
from decimal import Decimal

from backend.core.errors import ApiError

from .contract_excel_policy import amount_upper
from .contract_line_policy import money

# 电商采购抬头档案：键为物流快照的采购抬头 customsTitle/purchaseTitle 原文。
# 地址、经办人、电话、传真待业务补录；未收录的抬头按空值输出并在合同上留空。
BUYERS = {
    "上海毅烁供应链管理有限公司": {
        "address": "",
        "contact": "",
        "phone": "",
        "fax": "",
        "stamp": "",
    },
}

# 采购单号内嵌的 YYYYMMDD 日期段即交货期；不含日期时留空，不推测其他日期。
PO_DATE = re.compile(r"(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])")


def due_date(order_no):
    """从采购单号提取交货期；返回 (ISO 日期, 星期)；无法提取时返回空字符串。"""
    match = PO_DATE.search(order_no or "")
    if not match:
        return "", ""
    try:
        parsed = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return "", ""
    return parsed.isoformat(), "星期" + "一二三四五六日"[parsed.weekday()]


def _decimal(value, field):
    if value is None or value == "":
        raise ApiError(409, f"电商合同明细缺少{field}，未生成合同")
    parsed = Decimal(value)
    if not parsed.is_finite() or parsed.copy_abs() >= Decimal("1e13"):
        raise ApiError(409, f"电商合同明细{field}超出支持范围，未生成合同")
    return parsed


def items(lines):
    """明细 A–H 列：品名取申报品名，型号取规格，包装方式海关回执无来源，保持空白。"""
    result = []
    for line in lines:
        quantity = _decimal(line.get("quantity"), "数量")
        amount = _decimal(line.get("amount"), "金额")
        if quantity <= 0:
            raise ApiError(409, "电商合同明细数量必须为正数，未生成合同")
        unit_price = _decimal(line.get("unit_price"), "单价")
        name = line.get("declaration_name") or line.get("item_name") or ""
        if not name:
            raise ApiError(409, "电商合同明细缺少产品名称，未生成合同")
        result.append(
            {
                "number": str(len(result) + 1),
                "declareName": name,
                "specification": line.get("specification") or "",
                "packaging": "",
                "quantity": format(quantity.normalize(), "f"),
                "unit": line.get("unit") or "",
                "unitPrice": money(unit_price),
                "amount": money(amount),
            }
        )
    if not result:
        raise ApiError(409, "电商子采购单没有有效明细，未生成合同")
    return result


def view(head, lines, generated_on):
    """组装 subpo_contract.xlsx 填充字段；缺需方或采购单号时拒绝生成。"""
    buyer = (head.get("customs_title") or head.get("company_name") or "").strip()
    if not buyer:
        raise ApiError(409, "电商采购抬头缺失，未生成合同")
    order_no = (head.get("order_no") or "").strip()
    if not order_no:
        raise ApiError(409, "电商子采购单号缺失，未生成合同")
    rows = items(lines)
    total = sum((Decimal(row["amount"]) for row in rows), Decimal(0))
    due, week = due_date(order_no)
    profile = BUYERS.get(buyer, {})
    return {
        "company": buyer,
        # 请购单号取真实报关号：电商没有出口合同号，用可追溯的报关单号代替
        "soNum": head.get("declaration_no") or "",
        "gongfdm": "",
        "purchaseNumber": order_no,
        "totalAmount": money(total),
        "totalAmountChinese": amount_upper(total),
        "duedate": due,
        "week": week,
        "vendorNum": head.get("supplier_name") or "",
        "Address": "",
        "contacts": "",
        "phone": "",
        "fax": "",
        "trandate": generated_on.isoformat(),
        "buyerAddress": profile.get("address", ""),
        "buyerContact": profile.get("contact", ""),
        "buyerPhone": profile.get("phone", ""),
        "buyerFax": profile.get("fax", ""),
        "itemArr": rows,
    }
