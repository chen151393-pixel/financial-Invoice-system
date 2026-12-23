"""物流最终版的电商开票来源完整性；诊断保留字段路径供同步与审核共用。"""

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
