"""物流最终版的电商开票来源完整性与开票字段比较；诊断保留字段路径供同步与审核共用。"""

import json
import re
from decimal import Decimal, InvalidOperation

# 马帮自定义单号即 NS 母采购单号；与 matching 回写就绪规则使用同一格式。
PARENT_ORDER_NUMBER = re.compile(r"PO[A-Za-z0-9_-]{1,78}")


def _blank(value):
    return value is None or isinstance(value, str) and not value.strip()


def _positive(value):
    try:
        return Decimal(str(value)) > 0
    except (InvalidOperation, TypeError, ValueError):
        return False


def _raw(value):
    return "" if value is None else str(value)


def _number(value):
    """按数值比较，300 与 300.0000 视为相同；无法解析时退回原文。"""
    if _blank(value):
        return ""
    try:
        number = Decimal(str(value))
        # normalize 按上下文精度舍入，超长小数会被误判为相同；去尾零只处理文本。
        plain = format(number, "f")
    except (InvalidOperation, ValueError):
        return str(value)
    if "." in plain:
        plain = plain.rstrip("0").rstrip(".")
    return "0" if plain in ("-0", "") else plain


def _all_ordinary(rows):
    return all(
        "extraType" in row and row["extraType"] is None and row.get("invoiceRequired") is True for row in rows
    )


def alternate_invoice_defaults(record):
    """仅整单普通开票行有两种等价表示，供同版快照核对原始摘要。"""
    rows = record.get("rows")
    if not rows:
        return None
    if _all_ordinary(rows):
        alternate = [
            {key: value for key, value in row.items() if key not in ("extraType", "invoiceRequired")}
            for row in rows
        ]
    elif all("extraType" not in row and "invoiceRequired" not in row for row in rows):
        alternate = [dict(row, extraType=None, invoiceRequired=True) for row in rows]
    else:
        return None
    return {**record, "rows": alternate}


def _invoice_flags(row):
    # 缺字段、null、空串和非布尔值必须区分，避免 Python 把 1 与 True 判为相同。
    return tuple(
        json.dumps(row[key], sort_keys=True) if key in row else "" for key in ("extraType", "invoiceRequired")
    )


def invoicing_fields(record):
    """需要重新审核的开票字段；柜号、装柜日期、发布时间、商品编码、型号等其他字段变化不影响任务。

    项号、箱单行 ID 是定位到具体采购行的身份，币种决定金额含义，因此与开票字段一起比较。
    """
    rows = []
    items = record.get("rows") or []
    ordinary = _all_ordinary(items)
    for index, row in enumerate(items, 1):
        name = _raw(row.get("declarationName"))
        sources = sorted(
            (
                _raw(source.get("packingLineId")),
                _raw(source.get("supplier")).strip(),
                _raw(source.get("purchaseOrderNo")),
                _raw(source.get("customOrderNo")),
                _raw(source.get("unit")),
                _number(source.get("quantity")),
                _number(source.get("allocatedQuantity")),
                _number(source.get("taxIncludedUnitPrice")),
                _number(source.get("taxIncludedAmount")),
                # 报关品名缺失时子采购以 SKU 作为品名。
                "" if name else _raw(source.get("skuCode")),
            )
            for source in row.get("sources") or []
        )
        rows.append(
            (
                _raw(row.get("sequence")) or str(index),
                name,
                _raw(row.get("declarationUnit")),
                _number(row.get("quantity")),
                _number(row.get("unitPrice")),
                _number(row.get("totalAmount")),
                _raw(row.get("currency")),
                ("", "") if ordinary else _invoice_flags(row),
                sources,
            )
        )
    return _raw(record.get("declarationNo")), _raw(record.get("customsTitle")), sorted(rows)


def invoicing_issues(record):
    """返回缺失或无效的来源子字段；不把申报单价当成含税采购单价。"""
    issues = []
    unlinked = []
    has_sources = False
    for row_index, row in enumerate(record.get("rows") or [], 1):
        prefix = f"rows[{row_index - 1}].sources"
        sources = row.get("sources") or []
        if not sources:
            unlinked.append(f"{prefix}（报关项 {row.get('sequence') or row_index} 缺少 PO/箱单来源行）")
            continue
        has_sources = True
        for source_index, source in enumerate(sources):
            path = f"{prefix}[{source_index}]"
            # PO 行 ID 由上游可选提供；来源行的稳定身份为 箱单行 ID + 采购订单号，
            # 二者与供应商、单位共同构成开票所需的最小完整口径。
            for field in ("packingLineId", "purchaseOrderNo", "supplier", "unit"):
                if _blank(source.get(field)):
                    issues.append(f"{path}.{field} 缺失")
            for field in ("quantity", "allocatedQuantity", "taxIncludedUnitPrice", "taxIncludedAmount"):
                value = source.get(field)
                if _blank(value):
                    issues.append(f"{path}.{field} 缺失")
                elif not _positive(value):
                    issues.append(f"{path}.{field} 须为正数")
            if _positive(source.get("quantity")) and _positive(source.get("allocatedQuantity")):
                if Decimal(str(source["allocatedQuantity"])) > Decimal(str(source["quantity"])):
                    issues.append(f"{path}.allocatedQuantity 超过 quantity")
    # 同单存在采购来源时，未关联报关项只参与海关比对。整单无来源仍须提示。
    return issues if has_sources else unlinked


def parent_number_issues(record):
    """有采购来源的箱单行须带 PO 开头的马帮自定义单号，否则 NS 回写无法定位母采购单。

    只核对已关联来源的报关项；无来源报关项只参与海关比对，不在此提示。
    """
    issues = []
    for row_index, row in enumerate(record.get("rows") or [], 1):
        for source in row.get("sources") or []:
            number = str(source.get("customOrderNo") or "")
            if not PARENT_ORDER_NUMBER.fullmatch(number):
                packing = source.get("packingLineId") or "未标识"
                issues.append(f"报关项 {row.get('sequence') or row_index} 箱单行 {packing}")
    return issues
