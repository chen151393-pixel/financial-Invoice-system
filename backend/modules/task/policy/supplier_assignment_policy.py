"""供应商级分工口径：有当前生效人员即已分配。"""


def assigned_suppliers(owners):
    return {row.supplierId for row in owners if row.current is not None}
