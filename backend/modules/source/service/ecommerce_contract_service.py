"""任务预览、下载和通知共用电商合同模板和实时采购行，不写共享盘。"""

import hashlib

from backend.core.errors import ApiError
from backend.core.names import supplier_filename_name

from ..dao import contract_stamp_dao, logistics_declaration_source_dao, purchase_order_dao
from ..mapper import contract_excel_mapper
from ..policy import ecommerce_contract_policy as policy


def _group(connection, heads):
    ids = {head["logistics_declaration_id"] for head in heads.values() if head["logistics_declaration_id"]}
    sources = logistics_declaration_source_dao.by_declarations(connection, sorted(ids))
    pos = {
        (head_id, source["packing_line_id"]): source for head_id, rows in sources.items() for source in rows
    }
    result = {}
    for line in purchase_order_dao.lines(connection, list(heads)):
        head = heads[line["purchase_order_id"]]
        source = pos.get((head["logistics_declaration_id"], line["source_line_key"])) or {}
        line["source_po"] = policy.purchase_order_number(source)
        result.setdefault(line["purchase_order_id"], []).append(line)
    return result


def contract_rows(connection, order_ids):
    """供任务详情按合同口径预览，原始采购行继续独立核销。"""
    heads = {row["id"]: row for row in purchase_order_dao.ecommerce_heads(connection, order_ids)}
    return {
        order_id: policy.contract_items(heads[order_id], lines, trace=True)
        for order_id, lines in _group(connection, heads).items()
    }


def _filename(head):
    return f"{head['container_no'] or head['order_no']}_{supplier_filename_name(head['supplier_name'])}.xlsx"


def filenames(connection, order_ids):
    """{子采购单 ID: 柜号_供应商简称.xlsx}；只读单头，用于通知附件展示。"""
    wanted = sorted({int(value) for value in order_ids if value})
    if not wanted:
        return {}
    heads = {row["id"]: row for row in purchase_order_dao.ecommerce_heads(connection, wanted)}
    return {order_id: _filename(head) for order_id, head in heads.items()}


def contracts(connection, order_ids, *, contexts, expected_lines):
    """{子采购单 ID: {content, sha256, supplier, container_no, order_no}}；不落盘、不写库。"""
    wanted = sorted({int(value) for value in order_ids if value})
    if not wanted:
        return {}
    heads = {row["id"]: row for row in purchase_order_dao.ecommerce_heads(connection, wanted)}
    missing = [order_id for order_id in wanted if order_id not in heads]
    if missing:
        raise ApiError(409, "子采购单不存在或不属于电商，无法生成合同")
    foreign = [order_id for order_id, head in heads.items() if head["business_line"] != "ecommerce"]
    if foreign:
        raise ApiError(409, "外贸子采购合同的附件取自共享盘，不能按电商规则实时生成")
    grouped = _group(connection, heads)
    stamps = contract_stamp_dao.by_titles(
        connection, sorted({policy.buyer_title(head) for head in heads.values()})
    )
    result = {}
    for order_id in wanted:
        head = heads[order_id]
        context = contexts.get(order_id)
        if not context or (head["logistics_declaration_id"], head["ns_account"], head["declaration_no"]) != (
            context["logistics_declaration_id"],
            context["source_scope"],
            context["declaration_no"],
        ):
            raise ApiError(409, "电商子采购单与已审核报关来源不一致，未生成合同")
        if {line["id"] for line in grouped.get(order_id, [])} != expected_lines.get(order_id):
            raise ApiError(409, "合同采购行与任务范围不一致，请重新核实")
        fields = policy.view(head, grouped.get(order_id, []), context["export_contract_no"])
        content = contract_excel_mapper.render(
            fields, stamps.get(fields["company"]), use_template_stamp=False, ecommerce=True
        )
        result[order_id] = {
            "filename": _filename(head),
            "content": content,
            "sha256": hashlib.sha256(content).hexdigest(),
            "has_stamp": fields["company"] in stamps,
            "supplier": head.get("supplier_name") or "",
            "container_no": head.get("container_no") or "",
            "order_no": head.get("order_no") or "",
        }
    return result
