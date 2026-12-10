"""供应商级开票群与通知读取；任务、投递与维护页共用同一口径。"""

from ..dao import supplier_group_dao, supplier_setting_dao


def state(connection, supplier_id, *, lock=False):
    return {
        "binding": supplier_group_dao.by_supplier(connection, supplier_id, lock=lock),
        "setting": supplier_setting_dao.get(connection, supplier_id, lock=lock),
    }


def groups_for_tasks(connection, tasks):
    ids = sorted({row["supplier_id"] for row in tasks if row["supplier_id"]})
    defaults = supplier_group_dao.by_suppliers(connection, ids)
    return {row["id"]: defaults.get(row["supplier_id"]) for row in tasks}


def group_for_task(connection, task, *, lock=False):
    if not task["supplier_id"]:
        return None
    return state(connection, task["supplier_id"], lock=lock)["binding"]


def notify_for_suppliers(connection, supplier_ids):
    """没有设置的供应商默认开启通知。"""
    ids = sorted({supplier for supplier in supplier_ids if supplier})
    settings = supplier_setting_dao.by_suppliers(connection, ids)
    return {
        supplier: bool(settings[supplier]["notify_enabled"]) if supplier in settings else True
        for supplier in supplier_ids
    }
