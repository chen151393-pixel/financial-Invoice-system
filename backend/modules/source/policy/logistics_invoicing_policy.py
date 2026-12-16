"""物流最终版的电商开票来源完整性；诊断保留字段路径供同步与审核共用。"""

from decimal import Decimal, InvalidOperation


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
