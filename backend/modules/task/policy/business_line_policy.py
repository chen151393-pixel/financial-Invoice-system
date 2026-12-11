"""采购跟进与应收的业务范围开关。

开票跟进已接通电商开票任务（海关审核单审 → 生成开票任务）；应收看板仍只开放外贸。
"""

ECOMMERCE_REASON = "电商开票流程尚未接入，暂不提供应收、跟进和导出数据。"
RECOVERY_ECOMMERCE_REASON = "电商应收看板尚未接入，暂不提供应收和导出数据。"


def availability(business_line):
    return {
        "allowed": True,
        "reason": (
            "当前为外贸任务。"
            if business_line == "trade"
            else "当前为电商任务。"
            if business_line == "ecommerce"
            else "当前为全部业务线任务。"
        ),
    }


def recovery_availability(business_line):
    """应收看板：电商应收尚未接入，仍只开放外贸。"""
    if business_line == "ecommerce":
        return {"allowed": False, "reason": RECOVERY_ECOMMERCE_REASON}
    return availability(business_line)
