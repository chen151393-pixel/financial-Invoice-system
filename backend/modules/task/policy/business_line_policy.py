"""应收看板和开票跟进共用业务线范围。"""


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
