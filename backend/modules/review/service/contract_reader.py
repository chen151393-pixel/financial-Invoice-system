"""向合同生成提供实际海关回执商品与逐行比对身份，不提供海关销售金额或 NS 型号。"""

from backend.core.errors import ApiError

from ..dao import customs_contract_dao


def contract_customs_context(connection, declaration_no, *, source_sha256):
    rows = customs_contract_dao.current_rows(connection, declaration_no, source_sha256)
    if not rows:
        return None
    head = rows[0]
    if not head["approval_id"]:
        raise ApiError(409, "当前海关回执尚未完成对应来源的审核，未生成采购合同")
    return {
        "receipt_id": head["head_id"],
        "revision": head["head_revision"],
        "ns_declaration_id": head["ns_declaration_id"],
        "export_contract_no": "、".join(
            sorted({row["contract_no"].strip() for row in rows if (row["contract_no"] or "").strip()})
        ),
        "customs_lines": [
            {
                "item_no": row["item_no"],
                "name": row["name"],
                "specification": row["specification"] or "",
                "quantity": row["deal_quantity"],
                "unit": row["deal_unit"],
            }
            for row in rows
            if row["item_no"] is not None
        ],
        "groups": [
            {
                "items": list(group.get("items", [])),
                "ns_lines": [
                    {key: line.get(key) for key in ("id", "name", "quantity", "unit")}
                    for line in group.get("nsLines", [])
                ],
            }
            for group in (head["match_result"] or {}).get("groups", [])
        ],
    }
