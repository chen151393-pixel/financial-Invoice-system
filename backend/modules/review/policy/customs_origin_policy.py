"""回执业务线与来源身份分开判断，指定电商抬头不能据此获得物流审核资格。"""

from backend.core.names import normalize_name

SHARED_TITLES = {"上海绎色数码科技有限公司", "上海绎视数码科技有限公司"}
ECOMMERCE_TITLES = {
    "上海毅烁供应链管理有限公司": "毅烁",
    "上海泽尔电子商务有限公司": "泽尔",
}


def ecommerce_title(title):
    return normalize_name(title) in ECOMMERCE_TITLES


def title_visible(title, business_line):
    name = normalize_name(title)
    return name in SHARED_TITLES or (name in ECOMMERCE_TITLES) == (business_line == "ecommerce")


def shared_pending(title, origin):
    """共用抬头只扩大待核实回执的可见范围，不赋予任何一端审核权。"""
    return origin.get("businessLine") == "" and normalize_name(title) in SHARED_TITLES


def receipt_origin(title, origin):
    """指定抬头固定走电商；找不到唯一有效物流单时保留待匹配或冲突状态。"""
    if shared_pending(title, origin):
        return {**origin, "sourceLabel": "来源待核实"}
    short_name = ECOMMERCE_TITLES.get(normalize_name(title))
    if origin["sourceSystem"] == "logistics" or not short_name:
        return origin
    system = origin["sourceSystem"]
    if system == "ns":
        return {
            "businessLine": "ecommerce",
            "sourceSystem": "ambiguous",
            "sourceId": None,
            "sourceLabel": "来源待核实",
            "sourceReason": f"{short_name}为电商抬头，当前仅匹配到 NS 报关单，请核实报关单号和物流来源",
        }
    if system == "ambiguous":
        return {**origin, "businessLine": "ecommerce"}
    return {
        **origin,
        "businessLine": "ecommerce",
        "sourceLabel": "待匹配物流",
        "sourceReason": f"{short_name}为电商抬头，{origin['sourceReason']}，请核对报关单号或同步物流资料",
    }


def approval_origin_reason(origin, ns_id):
    # 双端可见的待核实回执也必须先匹配到唯一来源。
    if origin["sourceSystem"] in ("ambiguous", "unresolved"):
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
                "label": origin["sourceLabel"] if origin["businessLine"] == "ecommerce" else "待核实",
                "reason": reason,
            }
        )
    return view
