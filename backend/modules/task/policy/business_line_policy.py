"""采购三页首期只开放外贸；全部指当前已接入范围，不代表电商业务量为零。"""

ECOMMERCE_REASON = "电商开票流程尚未接入，暂不提供应收、跟进和导出数据。"


def availability(business_line):
    return {
        "allowed": business_line != "ecommerce",
        "reason": ECOMMERCE_REASON
        if business_line == "ecommerce"
        else "当前仅纳入已接入的外贸任务；电商开票流程尚未接入。"
        if business_line == "all"
        else "当前为外贸任务。",
    }
