"""将本轮保留的字段诊断与原始报关行对齐，供同步执行记录展示。"""

import re

FIELD_PATH = re.compile(r"rows\[(\d+)\]\.sources(?:\[(\d+)\]\.(\w+))?(.*)", re.DOTALL)
FIELD_LABELS = {
    "packingLineId": "箱单行编号",
    "purchaseOrderNo": "采购订单号",
    "supplier": "供应商",
    "unit": "单位",
    "quantity": "数量",
    "allocatedQuantity": "分配数量",
    "taxIncludedUnitPrice": "含税单价",
    "taxIncludedAmount": "含税金额",
}


def _reason(source_index, field, message):
    if source_index is None:
        return "缺少采购订单或箱单来源行"
    source = f"来源第 {int(source_index) + 1} 行"
    label = FIELD_LABELS.get(field)
    if label and message == "缺失":
        return f"{source}缺少{label}"
    if label and message == "须为正数":
        return f"{source}的{label}须大于零"
    if field == "allocatedQuantity" and message == "超过 quantity":
        return f"{source}的分配数量超过原数量"
    return f"{source}有字段异常"


def invoicing_issue_view(issue, records=()):
    identity = ("declarationId",) if issue.get("declarationId") else ("containerNo", "declarationNo", "customsTitle")
    matches = [record for record in records if all(record.get(key) == issue.get(key) for key in identity)]
    # 旧作业没有资料 ID，遇到同柜、同号、同抬头的多份资料时无法确定品名。
    rows = (matches[0].get("rows") if len(matches) == 1 else None) or []
    located, unlocated = {}, 0
    for field_path in issue["fields"]:
        match = FIELD_PATH.fullmatch(field_path)
        if not match:
            unlocated += 1
            continue
        row_index, source_index, field, message = match.groups()
        index = int(row_index)
        if index not in located:
            row = rows[index] if index < len(rows) else {}
            located[index] = {
                "rowNumber": index + 1,
                "sequence": row.get("sequence"),
                "productName": row.get("declarationName"),
                "reasons": [],
            }
        located[index]["reasons"].append(_reason(source_index, field, message.strip()))
    return {**issue, "rows": list(located.values()), "unlocatedFields": unlocated}
