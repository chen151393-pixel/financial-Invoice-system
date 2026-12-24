"""负责人历史版本的生效规则及供应商分配口径。"""


def owner_version_at(history, day):
    eligible = [row for row in history if row["effective_date"] <= day]
    # 取消时废止此前排定的同抬头计划；取消之后的新安排仍按各自日期生效。
    cancelled_at = max((row["id"] for row in eligible if not row["enabled"]), default=0)
    return max(
        (row for row in eligible if row["id"] >= cancelled_at),
        key=lambda row: (row["effective_date"], row["id"]),
        default=None,
    )


def active_owner_at(history, day):
    row = owner_version_at(history, day)
    return row if row and row["enabled"] else None


def scheduled_owner_versions(history, today):
    days = sorted({row["effective_date"] for row in history if row["effective_date"] > today})
    for day in days:
        if (row := owner_version_at(history, day)) and row["effective_date"] == day:
            yield row


def assigned_suppliers(owners, name_terms=()):
    """只匹配当前分工，默认负责人和抬头负责人命中同一家时只计一次。"""
    terms = tuple(term.casefold() for term in name_terms)
    return {
        row.supplierId
        for row in owners
        if row.current is not None
        and (not terms or any(term in row.current.memberName.casefold() for term in terms))
    }
