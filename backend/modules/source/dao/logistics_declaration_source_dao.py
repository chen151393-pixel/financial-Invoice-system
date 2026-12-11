"""物流报关项来源行明细的写入与读取；来源行属于 source_logistics_declarations。"""

from decimal import Decimal

from sqlalchemy import delete, select

from ..entity.logistics_declaration_source import logistics_declaration_sources


def _normalized_row(row, line_no):
    """接口 camelCase 映射到本地表字段；缺箱单行 ID 的行只保留在原始快照。

    PO 行 ID 由上游可选提供，稳定身份为 箱单行 ID + 采购订单号；缺失时按 NULL 保存。
    """
    if not row.get("packingLineId"):
        return None
    return {
        "line_no": str(line_no),
        "po_line_id": str(row["poLineId"]) if row.get("poLineId") else None,
        "packing_line_id": str(row["packingLineId"]),
        "purchase_order_no": row.get("purchaseOrderNo") or None,
        "custom_order_no": row.get("customOrderNo") or None,
        "supplier": row.get("supplier") or None,
        "sku_code": row.get("skuCode") or None,
        "tax_included_unit_price": _decimal(row.get("taxIncludedUnitPrice")),
        "tax_included_amount": _decimal(row.get("taxIncludedAmount")),
        "quantity": _decimal(row.get("quantity")),
        "unit": row.get("unit") or None,
        "allocated_quantity": _decimal(row.get("allocatedQuantity")),
    }


def _decimal(value):
    if value is None or value == "":
        return None
    return value


def replace(connection, declaration_id, version_id, rows, now):
    """整单替换当前版本的来源行；历史版本来源保留在来源快照 JSON 中。"""
    connection.execute(
        delete(logistics_declaration_sources).where(
            logistics_declaration_sources.c.declaration_id == declaration_id
        )
    )
    for row in rows or []:
        line_no = row.get("sequence") or ""
        for source in row.get("sources") or []:
            values = _normalized_row(source, line_no)
            if values is None:
                continue
            connection.execute(
                logistics_declaration_sources.insert().values(
                    **values,
                    declaration_id=declaration_id,
                    version_id=version_id,
                    created_at=now,
                    updated_at=now,
                )
            )


def by_declarations(connection, declaration_ids):
    """{来源主键: [来源行]}；行内含稳定 ID 与含税金额数量。"""
    if not declaration_ids:
        return {}
    rows = connection.execute(
        select(logistics_declaration_sources)
        .where(logistics_declaration_sources.c.declaration_id.in_(declaration_ids))
        .order_by(
            logistics_declaration_sources.c.declaration_id,
            logistics_declaration_sources.c.line_no,
            logistics_declaration_sources.c.id,
        )
    ).mappings()
    result = {}
    for row in rows:
        result.setdefault(row["declaration_id"], []).append(dict(row))
    return result


def ensure_snapshot(connection, declaration_id, version_id, rows, now):
    """在审核事务中修复当前快照的结构化投影，不修改来源快照或版本。"""
    expected = [
        values
        for row in rows or []
        for source in row.get("sources") or []
        if (values := _normalized_row(source, str(row.get("sequence") or ""))) is not None
    ]
    numeric = {"tax_included_unit_price", "tax_included_amount", "quantity", "allocated_quantity"}

    def signature(row):
        return tuple(
            Decimal(str(row[key])) if key in numeric and row[key] is not None else row[key]
            for key in expected[0]
        )

    found = by_declarations(connection, [declaration_id]).get(declaration_id, [])
    if (
        expected
        and len(expected) == len(found)
        and all(row["version_id"] == version_id for row in found)
        and sorted(map(signature, expected), key=str) == sorted(map(signature, found), key=str)
    ):
        return found
    replace(connection, declaration_id, version_id, rows, now)
    return by_declarations(connection, [declaration_id]).get(declaration_id, [])
