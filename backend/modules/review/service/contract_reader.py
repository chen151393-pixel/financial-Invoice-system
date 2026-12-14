"""向合同生成提供实际海关回执商品与逐行比对身份，不提供海关销售金额或 NS 型号。"""

from backend.core.errors import ApiError

from ..dao import customs_contract_dao, customs_receipt_dao
from .basis_reader import current_logistics


def _export_numbers(rows):
    return "、".join(
        sorted({row["contract_no"].strip() for row in rows if (row["contract_no"] or "").strip()})
    )


def ecommerce_contract_contexts(connection, approval_ids):
    """仅取仍与当前回执及物流最终版本相符的电商审核所对应的出口合同号。"""
    approvals = current_logistics(connection, approval_ids)
    lines = customs_receipt_dao.current_lines(
        connection, sorted({approval["receipt_id"] for approval, _ in approvals.values()})
    )
    return {
        key: {
            "export_contract_no": _export_numbers(lines.get(approval["receipt_id"], [])),
            "logistics_declaration_id": head["id"],
            "source_scope": head["scope_key"],
            "declaration_no": approval["declaration_no"],
        }
        for key, (approval, head) in approvals.items()
    }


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
        "export_contract_no": _export_numbers(rows),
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
