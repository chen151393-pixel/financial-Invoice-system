"""来源身份只读门面，不把分类 ID 当作 NS 子公司 ID。"""

from backend.core.names import normalize_name

from ..dao.writeback_context_dao import by_lines, ecommerce_origins, sub_order_counts


def writeback_context(connection, line_ids):
    contexts = by_lines(connection, line_ids)
    # 外贸快照保持原结构，避免升级后既有审核指纹变化。
    ids = [key for key, row in contexts.items() if row.pop("business_line") == "ecommerce"]
    if ids:
        originals = ecommerce_origins(connection, ids)
        for key in ids:
            row, origin = contexts[key], originals.get(key)
            row.update(
                business_line="ecommerce",
                subpo_id="",
                parent_id="",
                vendor_id="",
                company_ns_id="",
                parent_number="",
                mabang_id="",
            )
            if (
                origin
                and normalize_name(origin["supplier"] or "") == row["vendor_name_normalized"]
                and normalize_name(origin["customs_title"]) == row["company_name_normalized"]
            ):
                row.update(
                    parent_number=origin["custom_order_no"] or "", mabang_id=origin["purchase_order_no"] or ""
                )
    return contexts


def parent_sub_order_counts(connection, parent_ids):
    """母单下本地有效子采购单张数；回写据此判断“母单仅一张子采购单”。"""
    return sub_order_counts(connection, parent_ids)
