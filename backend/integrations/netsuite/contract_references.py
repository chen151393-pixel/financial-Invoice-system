"""合同明细对应的母采购编号；只查明确商品身份，不按供应商扩展其他合同。"""

from backend.core.errors import ApiError


def parent_numbers(ns, parent, vendor_id, lines, units):
    primary = str(parent.get("id") or "")
    identities = {(str(row.get("item_id") or ""), row.get("name")) for row in lines}
    candidates = list(
        dict.fromkeys(
            str(row["parent_id"])
            for row in units
            if row.get("parent_id")
            and (str(row.get("item_id") or ""), row.get("name")) in identities
            and str(row.get("item_id") or "")
        )
    )
    additional = [identity for identity in candidates if identity != primary]
    if not additional:
        return [parent.get("tranId") or ""]
    if any(
        not identity.isascii()
        or not identity.isdecimal()
        or not identity.startswith(tuple("123456789"))
        or len(identity) > 20
        for identity in additional
    ):
        raise ApiError(502, "报关行母采购引用无效，未生成合同")
    if len(additional) > 50:
        raise ApiError(409, "本合同关联母采购超过 50 张，请核对关联范围")
    names = [parent.get("tranId") or ""]
    for identity in additional:
        row = ns.request("GET", "purchaseOrder", identity, exact_numbers=True)["data"]
        if not isinstance(row, dict) or str(row.get("id")) != identity:
            raise ApiError(502, "报关行关联母采购未完整读取，未生成合同")
        # 同名同货品仍可能由不同供应商供货，不能把别家采购号带入本合同。
        if str((row.get("entity") or {}).get("id")) != vendor_id:
            continue
        if (
            not (parent.get("class") or {}).get("id")
            or str((row.get("class") or {}).get("id")) != str((parent.get("class") or {}).get("id"))
            or str((row.get("currency") or {}).get("id")) != str((parent.get("currency") or {}).get("id"))
            or not row.get("tranId")
        ):
            raise ApiError(409, "关联母采购的公司、币种或编号不一致，未生成合同")
        names.append(row["tranId"])
    return list(dict.fromkeys(names))
