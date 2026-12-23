"""只读开票依据门面：确认时重新核对来源摘要；不使用任务缓存作为审核依据。"""

from collections import defaultdict

from backend.modules.source.public import customs_origins_by_number, logistics_basis_versions, purchase_lines

from ..dao import customs_approval_dao, ecommerce_finance_dao, purchase_basis_dao


def ecommerce_finance_ids(connection, approval_ids):
    """按任务生成时的海关版本查询财务审核证据，保留旧版及历史单审的区别。"""
    return set(ecommerce_finance_dao.by_approvals(connection, approval_ids))


def current_logistics(connection, approval_ids):
    """按海关审核版本、物流环境和报关号唯一归属批量核实电商来源。"""
    approvals = customs_approval_dao.current_by_ids(connection, approval_ids)
    heads = logistics_basis_versions(connection, sorted({a["declaration_id"] for a in approvals.values()}))
    scopes = defaultdict(set)
    for head in heads.values():
        scopes[head["scope_key"]].add(head["declaration_no"])
    origins = {
        scope: customs_origins_by_number(connection, numbers, logistics_scope=scope)
        for scope, numbers in scopes.items()
    }
    result = {}
    for key, approval in approvals.items():
        head = heads.get(approval["declaration_id"])
        if not head or head["content_sha256"] != approval["source_sha256"]:
            continue
        origin = origins[head["scope_key"]].get(approval["declaration_no"], {})
        if origin.get("sourceSystem") == "logistics" and origin["sourceId"] == head["id"]:
            result[key] = (approval, head)
    return result


def logistics_refs(head):
    return {
        "logistics_declaration_id": head["id"],
        "source_scope": head["scope_key"],
        "version_id": head["version_id"],
        "content_sha256": head["content_sha256"],
    }


def current_bases(connection, line_ids, *, lock=False, sources=None):
    # 展示查询可复用同一连接已读取的来源；加锁确认仍自行重新读取，不能复用展示快照。
    if sources is None or lock:
        sources = purchase_lines(connection, line_ids, lock=lock)
    found = purchase_basis_dao.current(connection, line_ids, lock=lock)
    ids = {b["customs_approval_id"] for b in found.values() if b["customs_approval_id"] is not None}
    logistics = current_logistics(connection, ids) if ids else {}
    for line_id, basis in found.items():
        source = sources.get(line_id)
        reason = ""
        approval_id = basis["customs_approval_id"]
        if not source or not source["active"] or source["digest"] != basis["source_sha256"]:
            reason = "采购来源已变化，请重新审核开票依据"
        elif approval_id is not None and (
            approval_id not in logistics
            or logistics_refs(logistics[approval_id][1]) != basis["source_refs"]
            or source["business_line"] != "ecommerce"
            or source["logistics_declaration_id"] != basis["source_refs"]["logistics_declaration_id"]
            or source["ns_account"] != basis["source_refs"]["source_scope"]
        ):
            reason = "海关回执或物流来源已变化，请重新核实电商开票依据"
        # 来源与审核版本仍与冻结时一致的待复核依据可以直接恢复，无需重新审核。
        restorable = not reason and approval_id is not None and basis["status"] == "review_required"
        if basis["status"] != "active":
            reason = (
                "电商开票依据待复核，请核实海关审核" if approval_id else "开票依据待复核，请重新进行财务审核"
            )
        source_current = not reason
        if source_current and not basis["currency"]:
            reason = "子采购币种待核实，请在财务审核时补充结算证据"
        basis.update(allowed=not reason, reason=reason, source_current=source_current, restorable=restorable)
    return found


def basis_versions(connection, ids):
    return purchase_basis_dao.by_ids(connection, ids)
