"""只按有效电商任务的审核版本定位归档目录，不使用外贸 CD 编号。"""

from backend.core.errors import ApiError
from backend.modules.review.public import ecommerce_export_facts

from ..dao import task_dao


def ecommerce_archive_heads(connection, orders, *, logistics_scope):
    if not orders:
        return {}
    rows = task_dao.ecommerce_archive_origins(connection, sorted(orders))
    facts = ecommerce_export_facts(
        connection, [row["customs_approval_id"] for row in rows], logistics_scope=logistics_scope
    )
    heads = {}
    for row in rows:
        key = row["purchase_order_id"]
        origin = row["logistics_declaration_id"]
        fact = facts.get((row["customs_approval_id"], origin, row["source_scope"]))
        if key in heads or not fact or not origin or origin != orders[key]:
            raise ApiError(409, "电商子采购单的海关审核或物流来源已变化或不唯一，请核实后重试")
        heads[key] = fact
    if heads.keys() != orders.keys():
        raise ApiError(409, "未找到对应的有效电商开票任务，请核对双审状态和子采购单")
    return heads
