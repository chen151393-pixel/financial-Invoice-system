"""电商任务的依据有效性：海关审核记录仍对应当前回执版本才可继续办理。

电商没有财务审核与采购依据行，依据校验从 purchase_basis 换成海关审核 + 物流来源摘要；
调用方仍须自行核对物流来源是否换版（source 门面）。
"""

from ..dao import customs_approval_dao


def ecommerce_approvals_current(connection, approval_ids):
    """{审核 ID: {declaration_id, source_sha256}}；只含仍对应当前回执版本的审核。"""
    return customs_approval_dao.current_by_ids(connection, approval_ids)
