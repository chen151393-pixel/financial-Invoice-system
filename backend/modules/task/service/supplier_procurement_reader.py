"""供应商级群与通知索引：批量查询在供应商分页前执行。"""

from ..dao import supplier_group_dao, supplier_setting_dao


def load(connection, owners):
    legacy_ids = set(supplier_group_dao.supplier_ids(connection)) | set(
        supplier_setting_dao.disabled_ids(connection)
    )
    ids = sorted(legacy_ids | {row.supplierId for row in owners})
    defaults = supplier_group_dao.by_suppliers(connection, ids)
    settings = supplier_setting_dao.by_suppliers(connection, ids)
    grouped = {}
    for row in owners:
        grouped.setdefault(row.supplierId, []).append((row, defaults.get(row.supplierId), settings.get(row.supplierId)))
    groups = {key: [entry[1] for entry in values] for key, values in grouped.items()}
    bound = {key for key, values in groups.items() if values and all(values)} | (set(defaults) - set(grouped))
    muted = {
        key
        for key, values in grouped.items()
        if any(setting is not None and not setting["notify_enabled"] for _, _, setting in values)
    }
    muted |= {key for key, row in settings.items() if key not in grouped and not row["notify_enabled"]}
    return {
        "rows": grouped,
        "bound": bound,
        "muted": muted,
        "defaults": defaults,
        "settings": settings,
        "groups": {key: [group for group in values if group] for key, values in groups.items()}
        | {key: [group] for key, group in defaults.items() if key not in groups},
    }


def matching(index, *, group_names=(), owners=(), keyword="", enabled=None):
    def contains(value, terms):
        return not terms or any(term.casefold() in value.casefold() for term in terms)

    return {
        key
        for key, values in index["groups"].items()
        if any(
            (enabled is None or group["enabled"] == enabled)
            and contains(group["group_name"], group_names)
            and contains(group["owner_name"] + " " + group["owner_userid"], owners)
            and contains(
                " ".join(
                    str(group[column] or "")
                    for column in ("group_name", "chat_id", "owner_name", "owner_userid")
                ),
                [keyword] if keyword else [],
            )
            for group in values
        )
    }
