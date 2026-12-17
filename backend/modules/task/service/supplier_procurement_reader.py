"""供应商级群与通知索引：批量查询在供应商分页前执行。"""

from ..dao import supplier_group_dao, supplier_setting_dao


def load(connection):
    groups = supplier_group_dao.by_suppliers(connection, None)
    return {
        "bound": set(groups),
        "muted": set(supplier_setting_dao.disabled_ids(connection)),
        "groups": groups,
    }


def matching(index, *, group_names=(), owners=(), keyword="", enabled=None):
    def contains(value, terms):
        return not terms or any(term.casefold() in value.casefold() for term in terms)

    return {
        key
        for key, group in index["groups"].items()
        if (enabled is None or group["enabled"] == enabled)
        and contains(group["group_name"], group_names)
        and contains(group["owner_name"] + " " + group["owner_userid"], owners)
        and contains(
            " ".join(
                str(group[column] or "") for column in ("group_name", "chat_id", "owner_name", "owner_userid")
            ),
            [keyword] if keyword else [],
        )
    }
