"""供应商级分工口径：已维护的抬头全部有当前生效人员，才归为已分配。"""


def assigned_suppliers(owners):
    assigned = {}
    for row in owners:
        assigned[row.supplierId] = assigned.get(row.supplierId, True) and row.current is not None
    return {supplier_id for supplier_id, complete in assigned.items() if complete}
