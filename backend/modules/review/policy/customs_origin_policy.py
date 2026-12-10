"""本阶段来源归属与现有外贸审核隔离；不把物流主键送入 NS 审核和采购开票链路。"""


def approval_origin_reason(origin, ns_id):
    if origin["sourceSystem"] == "logistics":
        return "已识别物流电商来源；明细比对已接入，电商海关审核尚未接入"
    if origin["sourceSystem"] == "ambiguous":
        return origin["sourceReason"]
    if origin["sourceSystem"] == "ns" and origin["sourceId"] != ns_id:
        return "报关来源归属已变化，请刷新后核对"
    return ""


def apply_origin(view, origin, ns_id):
    reason = approval_origin_reason(origin, ns_id)
    if reason:
        return view.model_copy(
            update={
                "allowed": False,
                "autoAllowed": False,
                "approved": False,
                "label": "待核实",
                "reason": reason,
            }
        )
    return view
