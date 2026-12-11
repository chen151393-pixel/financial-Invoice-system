"""电商子采购合同：通知供应商时按当前数据实时生成，不写共享盘。

外贸合同从 NS 下载后归档；电商没有 NS 母采购单，合同只作为通知附件带出，
每次发送时按当前子采购行重新生成，内容变化自然反映在通知快照摘要中。
"""

import hashlib
from datetime import datetime
from zoneinfo import ZoneInfo

from backend.core.errors import ApiError
from backend.core.names import supplier_filename_name

from ..dao import purchase_order_dao
from ..mapper import contract_excel_mapper
from ..policy import ecommerce_contract_policy as policy


def _group(lines):
    result = {}
    for line in lines:
        result.setdefault(line["purchase_order_id"], []).append(line)
    return result


def filenames(connection, order_ids):
    """{子采购单 ID: 柜号_供应商简称.xlsx}；只读单头，用于通知附件展示。"""
    wanted = sorted({int(value) for value in order_ids if value})
    if not wanted:
        return {}
    heads = {row["id"]: row for row in purchase_order_dao.ecommerce_heads(connection, wanted)}
    return {
        order_id: f"{head['container_no'] or head['order_no']}_{supplier_filename_name(head['supplier_name'])}.xlsx"
        for order_id, head in heads.items()
    }


def contracts(connection, order_ids):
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
    grouped = _group(purchase_order_dao.lines(connection, wanted))
    generated_on = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    result = {}
    for order_id in wanted:
        head = heads[order_id]
        if not head.get("logistics_declaration_id"):
            raise ApiError(409, "电商子采购单缺少物流来源，无法生成合同")
        content = contract_excel_mapper.render(policy.view(head, grouped.get(order_id, []), generated_on))
        result[order_id] = {
            "content": content,
            "sha256": hashlib.sha256(content).hexdigest(),
            "supplier": head.get("supplier_name") or "",
            "container_no": head.get("container_no") or "",
            "order_no": head.get("order_no") or "",
        }
    return result
