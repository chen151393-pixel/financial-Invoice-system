"""采购开票任务台的节点文案与下一步提示，纯函数。

节点是否完成沿用详情页六个节点的判定（task_mapper.steps）；任务台按"当前节点"（最后一个已完成节点之后的第一个未完成节点，
未发生但已被越过的节点为 skipped，不作为分区）归类。
财务审核节点对已生成的任务总是完成，不作为任务台分区；已完成任务归入 done。
"""

# 任务台分区：按当前节点表达"在等什么"，顺序与流程一致
NODES = ("documents", "notification", "invoices", "comparison", "completion", "done")
NODE_LABELS = {
    "documents": "待存合同",
    "notification": "待通知供应商",
    "invoices": "待供应商开票",
    "comparison": "部分收票",
    "completion": "待补资料",
    "done": "已完成",
}
# 节点卡片一行排开七张，说明保持一句短话
NODE_HINTS = {
    "documents": "子采购合同未全部归档",
    "notification": "合同已归档，待通知开票",
    "invoices": "已通知，等待发票到达",
    "comparison": "已收部分发票，剩余待开",
    "completion": "发票已收齐，资料未齐",
    "done": "发票已收齐，任务已完结",
}
ECOMMERCE_HINTS = {
    **NODE_HINTS,
    "documents": "历史任务资料待核实",
    "notification": "合同随开票通知生成",
    "completion": "发票已收齐，待补回签或发票文件",
}
NEXT_ACTIONS = {
    "documents": "系统自动从 NS 下载子采购合同；下载失败时进入跟进详情重试。",
    "notification": "通知供应商开票：在跟进详情中企微群发，或线下发送后登记。",
    "invoices": "跟进供应商开票；发票比对通过后自动更新收票进度。",
    "comparison": "跟进剩余发票；财务在发票比对页审核后自动更新。",
    "done": "任务已完结，无需处理。",
}


def declaration_key(row):
    """按报关来源主键合并，不以柜号、子采购单号或缺失的 CD 号代替报关单。"""
    ecommerce = row["business_line"] == "ecommerce"
    scope = row["source_scope"] if ecommerce else row["ns_account"]
    source_id = row["logistics_declaration_id"] if ecommerce else row["customs_declaration_id"]
    if not scope or not source_id or not row["currency"]:
        return ("task", row["id"])
    return (row["business_line"], scope, source_id, row["currency"])


def next_action(node, missing):
    if node != "completion":
        return NEXT_ACTIONS[node]
    text = f"补齐资料：{'、'.join(missing)}。" if missing else "资料到齐后自动完结。"
    if "回签合同" in missing:
        text += "回签合同可在开票跟进页批量上传。"
    return text


def pending_materials(node, missing, reminders):
    """标签旁列出的待补资料：影响完结的缺件到待补资料节点才列出，提醒补传的文件始终列出。"""
    return [*(missing if node == "completion" else []), *reminders]


def current_node(steps):
    """第一个处于当前状态的节点；已完成或没有当前节点的任务归入 done。"""
    return next((step.key for step in steps if step.state == "current"), "done")
