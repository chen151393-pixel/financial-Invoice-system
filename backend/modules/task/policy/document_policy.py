"""资料齐全规则（2026-10-23 业务确认），纯函数。

完结所需资料：每张子采购单的子采购合同与回签合同，以及所属报关单的报关单、销售合同、发票。
报关资料下载失败或未完成不影响通知供应商，只影响完结。
"""

DECLARATION_DOCUMENTS = {"customs_declaration": "报关单", "sales_contract": "销售合同", "invoice": "发票"}
# 文件归档名沿用既有规则；展示名称明确区分 NS 报关发票与供应商进项发票。
DECLARATION_DOCUMENT_LABELS = {**DECLARATION_DOCUMENTS, "invoice": "报关发票（NS 下载）"}


def revoke_block(task, contract, basis_reason):
    if not contract or not contract["active"]:
        return "该子采购单尚未上传回签合同"
    if task["status"] == "superseded":
        return "任务已被替代，不能撤销上传"
    if task["status"] == "completed":
        return "任务已完结，不能撤销上传"
    if (task["business_line"] == "ecommerce") != (contract["logistics_declaration_id"] is not None):
        return "回签合同与任务业务端不一致"
    return basis_reason


def linked_revoke_block(task_id, linked):
    """linked：[(任务 ID, 不能撤销的原因)]；本任务的原因优先，其他关联任务的原因标明来源。"""
    blocks = [(key, reason) for key, reason in linked if reason]
    own = next((reason for key, reason in blocks if key == task_id), "")
    if own or not blocks:
        return own
    key, reason = blocks[0]
    return f"该子采购单还关联任务 #{key}：{reason}"


def missing_documents(order_ids, archived_contracts, declaration_rows, signed_orders, business_line="trade"):
    """返回尚未到齐的资料名称列表；为空表示资料齐全。

    archived_contracts / signed_orders：已归档子采购合同、已上传回签合同的子采购单 ID 集合；
    declaration_rows：{资料类型: 记录}，记录 status 为 archived 才算到齐。

    电商合同随通知实时生成、不落共享盘，且没有 NS 报关资料可下载，完结只要求回签合同。
    """
    orders = set(order_ids)
    missing = []
    if business_line == "ecommerce":
        if not orders <= set(signed_orders):
            missing.append("回签合同")
        return missing
    if not orders <= set(archived_contracts):
        missing.append("子采购合同")
    for doc_type, label in DECLARATION_DOCUMENT_LABELS.items():
        if (declaration_rows.get(doc_type) or {}).get("status") != "archived":
            missing.append(label)
    if not orders <= set(signed_orders):
        missing.append("回签合同")
    return missing
