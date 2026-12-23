"""物流来源（电商）报关明细的只读读取，供海关回执比对使用。

明细只存在于来源快照 JSON，字段名沿用上游；本模块只做字段映射，不换算单位、不计算金额，
也不把物流来源当作 NS 报关单（不生成 NS 身份、不写采购依据）。
"""

from decimal import Decimal, InvalidOperation

from backend.integrations.logistics.contract import FINAL_PROTOCOL

from ..dao import ecommerce_review_dao, logistics_declaration_source_dao
from ..dao import logistics_declaration_dao as dao
from ..policy.logistics_invoicing_policy import invoicing_issues, parent_number_issues


def declarations_by_ids(connection, ids, *, logistics_scope="", include_invoicing_issues=False):
    """{来源主键: 比对用报关来源}；未找到或不属于当前环境的主键不会出现在结果中。"""
    wanted = sorted({int(value) for value in ids if value})
    result = {}
    for row in dao.snapshots_by_ids(connection, logistics_scope, wanted):
        source = _declaration(row)
        if include_invoicing_issues:
            source["invoicingIssues"] = invoicing_issues(row["snapshot"] or {})
            source["parentNumberIssues"] = parent_number_issues(row["snapshot"] or {})
        result[row["id"]] = source
    return result


def sources_by_ids(connection, ids):
    """{物流来源主键: [PO/箱单来源行]}；供开票任务按稳定 ID 使用，不参与海关比对。"""
    wanted = sorted({int(value) for value in ids if value})
    return logistics_declaration_source_dao.by_declarations(connection, wanted)


def invoicing_issues_by_ids(connection, ids):
    """{物流来源主键: 开票字段问题}；审核提交时读取当前快照复核。"""
    wanted = sorted({int(value) for value in ids if value})
    return {
        row["id"]: invoicing_issues(row["snapshot"] or {}) for row in dao.heads_by_ids(connection, wanted)
    }


def ecommerce_review_listing(connection, scope, **filters):
    return ecommerce_review_dao.listing(connection, scope, FINAL_PROTOCOL, **filters)


def ecommerce_workbench_heads(connection, scope):
    return ecommerce_review_dao.workbench_heads(connection, scope, FINAL_PROTOCOL)


def ecommerce_review_purchase_counts(connection, scope, declaration_ids):
    return ecommerce_review_dao.purchase_counts(connection, scope, declaration_ids)


def ecommerce_review_purchase_line_ids(connection, scope, declaration_ids):
    return ecommerce_review_dao.active_purchase_line_ids(connection, scope, declaration_ids)


def ecommerce_review_detail(connection, scope, declaration_id):
    return ecommerce_review_dao.detail(connection, scope, FINAL_PROTOCOL, declaration_id)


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
