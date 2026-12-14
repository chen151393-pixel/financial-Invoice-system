"""将子采购合同绑定到原任务的海关审核与有效采购行。"""

from collections import defaultdict

from backend.core.errors import ApiError
from backend.modules.review.public import ecommerce_contract_contexts
from backend.modules.source.public import ecommerce_contracts


def generate_contracts(connection, order_ids, tasks, lines):
    wanted = set(order_ids)
    owners = {row["id"]: row for row in tasks}
    approvals = ecommerce_contract_contexts(
        connection, sorted({row["customs_approval_id"] for row in tasks if row.get("customs_approval_id")})
    )
    contexts, expected_lines = {}, defaultdict(set)
    for line in lines:
        order_id = line["purchase_order_id"]
        if order_id not in wanted:
            continue
        task = owners[line["task_id"]]
        context = approvals.get(task.get("customs_approval_id"))
        if (
            not context
            or task["logistics_declaration_id"] != context["logistics_declaration_id"]
            or task["source_scope"] != context["source_scope"]
            or (order_id in contexts and contexts[order_id] != context)
        ):
            raise ApiError(409, "电商合同对应的海关审核或物流来源已变化，请重新核实")
        contexts[order_id] = context
        expected_lines[order_id].add(line["purchase_line_id"])
    if contexts.keys() != wanted:
        raise ApiError(409, "子采购单缺少对应的开票任务，未生成合同")
    return ecommerce_contracts(connection, sorted(wanted), contexts=contexts, expected_lines=expected_lines)
