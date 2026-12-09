"""identity 对外只读门面：操作者姓名及业务分工成员目录。"""

from .dao import department_dao, user_dao
from .policy.directory_display_policy import covered_departments
from .policy.login_policy import feishu_user_id
from .policy.user_business_policy import business_profile

SYSTEM_ACTORS = {"system": "系统", "user:local-demo-seed": "本地演示账号"}


def assignment_members(connection, *, directory_group=None, query="", business_line=None):
    """本地已导入的飞书成员目录，供业务负责人选择；不以平台登录启用状态决定业务分工。"""
    rows = user_dao.all_users(connection)
    if directory_group is not None:
        _, covered = covered_departments(department_dao.all_departments(connection))
        wanted = covered.get(directory_group, set())
        memberships = user_dao.departments_by_user(connection)
        rows = [row for row in rows if wanted & memberships.get(row["id"], set())]
    term = query.strip().casefold()
    return [
        {"id": str(row["id"]), "name": row["name"], "active": row["active"]}
        for row in rows
        if term in row["name"].casefold()
        and (
            business_line is None
            or (
                directory_group in ("purchase", "finance")
                and business_profile(row, memberships.get(row["id"], set()), covered)["dutyType"]
                == directory_group
                and business_line in row["business_lines"]
            )
        )
    ]


def actor_names(connection, actors):
    """{操作者标识: 显示名称}。

    飞书账号（user:fs:<user_id>）取本地飞书人员副本的姓名；人员停用后副本保留，历史记录仍可显示姓名。
    system 显示“系统”，历史演示种子账号显示“本地演示账号”；其他未知标识原样返回，不臆造人员姓名。
    """
    actors = {actor for actor in actors if actor}
    ids = {actor: feishu_user_id(actor) for actor in actors}
    names = user_dao.names_by_user_ids(connection, [user_id for user_id in ids.values() if user_id])
    return {actor: SYSTEM_ACTORS.get(actor) or names.get(ids[actor]) or actor for actor in actors}
