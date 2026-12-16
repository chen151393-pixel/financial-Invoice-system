"""复核通知范围的电商抬头及冻结依据，保留已提交的发送回执核实入口。"""

from backend.core.errors import ApiError
from backend.modules.review.public import ECOMMERCE_INVOICE_EXEMPT_REASON, ecommerce_invoicing_reason
from backend.modules.source.public import logistics_basis_versions

from ..dao import task_dao
from .basis_guard import reason as basis_reason


def title_blocks(connection, tasks):
    ecommerce = [task for task in tasks if task["business_line"] == "ecommerce"]
    heads = logistics_basis_versions(
        connection,
        {task["logistics_declaration_id"] for task in ecommerce if task["logistics_declaration_id"]},
    )
    return {
        task["id"]: ECOMMERCE_INVOICE_EXEMPT_REASON
        for task in ecommerce
        if (head := heads.get(task["logistics_declaration_id"]))
        and head["scope_key"] == task["source_scope"]
        and ecommerce_invoicing_reason(head["customs_title"]) == ECOMMERCE_INVOICE_EXEMPT_REASON
    }


def reason(connection, task_id):
    task = task_dao.get(connection, task_id)
    if task:
        if block := title_blocks(connection, [task]).get(task_id):
            return block
    return basis_reason(connection, task_id)


def require_current(connection, task_id):
    if block := reason(connection, task_id):
        raise ApiError(409, block)
