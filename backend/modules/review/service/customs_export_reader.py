"""采购应收只读出口日期：真实海关回执当前值，关联唯一的有效 NS 来源。"""

from collections import defaultdict

from backend.modules.source.public import customs_origins_by_number

from ..dao import customs_receipt_dao
from ..policy.customs_origin_policy import receipt_origin


def customs_export_dates(connection, declaration_ids, *, logistics_scope=""):
    """{NS 报关本地 ID: 海关出口日期}；缺日期、重号或跨来源歧义均不猜测。"""
    heads = customs_receipt_dao.export_heads(connection, declaration_ids)
    origins = customs_origins_by_number(
        connection, [row["declaration_no"] for row in heads], logistics_scope=logistics_scope
    )
    grouped = defaultdict(list)
    for head in heads:
        grouped[head["ns_declaration_id"]].append(head)
    result = {}
    for declaration_id, rows in grouped.items():
        if len(rows) != 1:
            continue
        head = rows[0]
        origin = receipt_origin(head["title_name"], origins[head["declaration_no"]])
        if (
            head["match_status"] in ("matched", "split_matched", "different")
            and origin["sourceSystem"] == "ns"
            and origin["sourceId"] == declaration_id
            and head["export_date"] is not None
        ):
            result[declaration_id] = head["export_date"]
    return result
