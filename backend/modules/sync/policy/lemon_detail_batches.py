"""按实际需要明细的票数切分，未选类型的票头也只交给一个分片处理。"""

from dataclasses import dataclass
from datetime import date
from itertools import groupby

from backend.core.errors import ApiError

DETAIL_BATCH_SIZE = 40
MAX_TIMEOUT_SPLITS = 2


@dataclass(frozen=True)
class DetailSplit:
    windows: list
    reason: str


def scoped_records(records, scope, professional):
    """子分片重新查列表时只认已冻结的来源编号，不依赖上游排序或分页位置。"""
    if not scope:
        return records
    if scope["professional"] != professional:
        raise ApiError(409, "分批期间账套版本已变化，本次未保存")
    expected = set(scope["sourceIds"])
    selected = [row for row in records if row["InvoiceId"] in expected]
    if len(selected) != len(expected) or {row["InvoiceId"] for row in selected} != expected:
        raise ApiError(409, "分批期间发票列表已变化，未能找齐本批发票，请核实原票")
    return selected


def _day(row):
    value = row.get("InvoiceDateText") or row.get("InvoiceDate")
    try:
        return date.fromisoformat(value[:10])
    except (ValueError, TypeError):
        raise ApiError(422, "发票开票日期格式异常，无法按日期分批") from None


def detail_groups(records, selected_ids, limit=DETAIL_BATCH_SIZE):
    if len(selected_ids) <= limit:
        return [records]
    groups, current, count = [], [], 0
    # 尽量保留整日，单日过大时再按来源编号拆。未选类型不消耗明细请求额度。
    ordered = sorted(records, key=lambda row: (_day(row), row["InvoiceId"]))
    for _, rows in groupby(ordered, key=_day):
        day = list(rows)
        needed = sum(row["InvoiceId"] in selected_ids for row in day)
        if count and count + needed > limit:
            groups.append(current)
            current, count = [], 0
        for row in day:
            if row["InvoiceId"] in selected_ids:
                if count == limit:
                    groups.append(current)
                    current, count = [], 0
                count += 1
            current.append(row)
    return [*groups, current]


def split_details(groups, body, professional, timeout_depth):
    windows = []
    for group in groups:
        start, end = _day(group[0]), _day(group[-1])
        if start.isoformat() < body.startDate or end.isoformat() > body.endDate:
            raise ApiError(422, "上游返回日期范围外的发票，本次未保存")
        scope = {
            "professional": professional,
            "sourceIds": [row["InvoiceId"] for row in group],
            "timeoutDepth": timeout_depth,
        }
        windows.append((start, end, scope))
    reason = "明细读取超时，已缩小批次" if timeout_depth else "按商品明细票数自动分批"
    return DetailSplit(windows, reason)
