"""当前抬头优先，未独立维护才沿用原供应商默认；任务与维护页共用。"""

import hashlib
import json

from ..dao import supplier_company_config_dao as company_dao
from ..dao import supplier_group_dao, supplier_setting_dao


def resolve(supplier_id, company_id, pair, default_group, default_setting):
    if pair:
        group = {**pair, "enabled": pair["notify_enabled"]} if pair["chat_id"] else None
        return group, pair
    return default_group, default_setting


def state(connection, supplier_id, company_id, *, lock=False):
    pair = company_dao.get(connection, supplier_id, company_id, lock=lock) if company_id is not None else None
    default_group = supplier_group_dao.by_supplier(connection, supplier_id, lock=lock)
    default_setting = supplier_setting_dao.get(connection, supplier_id, lock=lock)
    group, setting = resolve(supplier_id, company_id, pair, default_group, default_setting)
    inherited = hashlib.sha256(
        json.dumps(
            {
                "group": default_group["version"] if default_group else 0,
                "notify": default_setting["version"] if default_setting else 0,
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return {
        "binding": group,
        "setting": setting,
        "pair": pair,
        "companyRevision": pair["version"] if pair else 0,
        "inheritedRevision": inherited if company_id is not None and not pair else None,
        "inherited": company_id is not None and not pair,
    }


def groups_for_tasks(connection, tasks):
    ids = sorted({row["supplier_id"] for row in tasks if row["supplier_id"]})
    pairs = company_dao.by_suppliers(connection, ids)
    defaults = supplier_group_dao.by_suppliers(connection, ids)
    return {
        row["id"]: resolve(
            row["supplier_id"],
            row["company_id"],
            pairs.get((row["supplier_id"], row["company_id"])),
            defaults.get(row["supplier_id"]),
            None,
        )[0]
        for row in tasks
    }


def group_for_task(connection, task, *, lock=False):
    return state(connection, task["supplier_id"], task["company_id"], lock=lock)["binding"]


def notify_for_pairs(connection, pairs):
    pairs = set(pairs)
    ids = sorted({supplier for supplier, _ in pairs if supplier})
    explicit = company_dao.by_suppliers(connection, ids)
    defaults = supplier_setting_dao.by_suppliers(connection, ids)
    return {
        key: bool(row["notify_enabled"]) if (row := explicit.get(key, defaults.get(key[0]))) else True
        for key in pairs
    }
