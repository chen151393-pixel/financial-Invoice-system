"""物流来源（电商）报关明细的只读读取，供海关回执比对使用。

明细只存在于来源快照 JSON，字段名沿用上游；本模块只做字段映射，不换算单位、不计算金额，
也不把物流来源当作 NS 报关单（不生成 NS 身份、不写采购依据）。
"""

from decimal import Decimal, InvalidOperation

from ..dao import logistics_declaration_dao as dao


def declarations_by_ids(connection, ids, *, logistics_scope=""):
    """{来源主键: 比对用报关来源}；未找到或不属于当前环境的主键不会出现在结果中。"""
    wanted = sorted({int(value) for value in ids if value})
    return {
        row["id"]: _declaration(row)
        for row in dao.snapshots_by_ids(connection, logistics_scope, wanted)
    }


def _declaration(row):
    snapshot = row["snapshot"] or {}
    rows = snapshot.get("rows") or []
    return {
        "id": row["id"],
        "recordNo": row["container_no"] or row["external_id"],
        "declarationNo": row["declaration_no"],
        "containerNo": row["container_no"],
        "title": row["customs_title"],
        "versionId": row["version_id"],
        "contentSha256": row["content_sha256"],
        "lines": [_line(index, values) for index, values in enumerate(rows, start=1)],
    }


def _line(index, values):
    """行身份用快照内的项序号；品名、申报单位、数量与总金额按上游原文映射。"""
    return {
        "id": index,
        "line_no": str(values.get("sequence") or index),
        "item_code": values.get("hsCode") or "",
        "name": values.get("declarationName") or "",
        "specification": values.get("model") or "",
        "quantity": _decimal(values.get("quantity")),
        "unit": values.get("declarationUnit") or "",
        "currency": str(values.get("currency") or "").strip().upper(),
        "amount": _decimal(values.get("totalAmount")),
    }


def _decimal(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
