"""子采购行比对上下文（经 public.py 暴露给 matching，需传入调用方的数据库连接）。

line_digest 覆盖比对用到的全部来源字段：建议生成后子采购行或币种变化时，摘要改变，比对依据过期。
"""

import hashlib
import json

from backend.core.names import normalize_name
from backend.core.unit_labels import unit_label

from ..dao import purchase_order_dao
from ..dao.unit_dictionary_dao import unit_names
from ..policy.content_digest import canonical

FIELDS = (
    "ns_account",
    "supplier_id",
    "company_id",
    "parent_order_id",
    "parent_relation_status",
    "source_line_key",
    "purchase_order_id",
    "order_no",
    "parent_order_no",
    "supplier_name",
    "supplier_name_normalized",
    "company_name",
    "company_name_normalized",
    "item_name",
    "declaration_name",
    "item_name_normalized",
    "specification",
    "quantity",
    "unit",
    "amount",
    "currency",
    "currency_source",
    "currency_issue",
)


def line_digest(context):
    content = {key: canonical(context[key]) for key in FIELDS} | {"active": context["active"]}
    # 仅扩展电商摘要，避免既有外贸依据和待审建议被整体判为过期。
    if context.get("business_line") == "ecommerce":
        content.update(
            logistics_declaration_id=context["logistics_declaration_id"],
            unit_price=canonical(context["unit_price"]),
        )
    return hashlib.sha256(
        json.dumps(content, ensure_ascii=False, sort_keys=True, default=str).encode()
    ).hexdigest()


def supplier_line_ids(connection, supplier_id=None, *, name_terms=()):
    """按供应商 ID 或名称部分匹配获取子采购行 ID；多名称取并集，与 ID 取交集。"""
    return purchase_order_dao.line_ids_by_supplier(connection, supplier_id, name_terms=name_terms)


def purchase_lines(connection, line_ids, *, lock=False):
    """{子采购行 ID: 比对上下文}；active 为子采购单与行均有效。"""
    result = {}
    names = unit_names(connection)
    for row in purchase_order_dao.line_context(connection, sorted(set(line_ids)), lock=lock):
        context = {key: row[key] for key in FIELDS}
        context.update(
            business_line=row["business_line"],
            logistics_declaration_id=row["logistics_declaration_id"],
            unit_price=row["unit_price"],
        )
        if row["business_line"] == "ecommerce":
            context["company_name"] = (row["customs_title"] or "").strip()
            context["company_name_normalized"] = normalize_name(context["company_name"])
        context["active"] = bool(row["is_active"] and row["order_active"])
        context["digest"] = line_digest(context)
        # NS 单位存编号，比对须用字典名称；不参与摘要，字典调整不会使已有建议过期
        context["unit_name"] = unit_label(row["unit"], names)
        # 税率供发票整单比对核对税额；不参与摘要，补同步税率不会使已有建议过期
        context["tax_rate"] = row["tax_rate"]
        # 备注可填写关联销售单号；与单位名称一样实时核验，不改变既有分配摘要。
        context["sales_order_no"] = row["sales_order_no"]
        context["source_refs"] = {
            "purchase_raw_record_id": row["raw_record_id"],
            "currency_raw_record_id": row["currency_raw_record_id"],
        }
        result[row["id"]] = context
    return result


def line_declarations(connection, line_ids):
    """子采购行所属子采购单号与报关单 ID，供 matching 归档发票文件时确定报关单文件夹。"""
    return purchase_order_dao.line_declarations(connection, line_ids)
