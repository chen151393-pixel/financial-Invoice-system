"""飞书成员、本地账号基本资料、所属部门与个人角色。"""

from sqlalchemy import delete, insert, select, update

from backend.core.errors import ApiError

from ..entity import user_departments, user_roles, users
from ..policy.user_deletion_policy import DELETED

# 本地删除保留人员主键和历史姓名。只有同步按飞书 ID 回查时需要识别原副本。
_imported = users.c.inactive_reason.is_distinct_from(DELETED)
# 凭证只由密码登录 DAO 读取，不能混入成员快照或审计。
_profile = tuple(c for c in users.c if c.name != "password_digest")


def get(connection, pk, *, lock=False):
    query = select(*_profile).where(users.c.id == pk, _imported)
    if lock:
        query = query.with_for_update()
    row = connection.execute(query).mappings().first()
    return dict(row) if row else None


def by_user_id(connection, user_id, *, include_deleted=False):
    query = select(*_profile).where(users.c.user_id == user_id)
    if not include_deleted:
        query = query.where(_imported)
    row = connection.execute(query).mappings().first()
    return dict(row) if row else None


def names_by_user_ids(connection, user_ids):
    """{飞书 user_id: 姓名}；含已停用人员，供历史操作记录显示姓名。"""
    if not user_ids:
        return {}
    query = select(users.c.user_id, users.c.name).where(users.c.user_id.in_(sorted(set(user_ids))))
    return {row.user_id: row.name for row in connection.execute(query)}


def all_users(connection, *, include_local=False):
    query = (
        select(*_profile)
        .where(_imported, True if include_local else users.c.local_username.is_(None))
        .order_by(users.c.active.desc(), users.c.name, users.c.id)
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def deleted_user_ids(connection):
    query = select(users.c.user_id).where(
        users.c.inactive_reason == DELETED, users.c.local_username.is_(None)
    )
    return set(connection.execute(query).scalars())


def departments_by_user(connection, user_pks=None):
    query = select(user_departments.c.user_id, user_departments.c.department_id)
    if user_pks is not None:
        query = query.where(user_departments.c.user_id.in_(user_pks))
    result = {}
    for row in connection.execute(query):
        result.setdefault(row.user_id, set()).add(row.department_id)
    return result


def roles_by_user(connection, user_pks=None):
    query = select(user_roles.c.user_id, user_roles.c.role)
    if user_pks is not None:
        query = query.where(user_roles.c.user_id.in_(user_pks))
    result = {}
    for row in connection.execute(query):
        result.setdefault(row.user_id, set()).add(row.role)
    return result


def save(connection, values, now):
    """按飞书 user_id 新增或更新人员；返回 (本地主键, 是否新增, 是否有变化)。"""
    row = by_user_id(connection, values["user_id"], include_deleted=True)
    if row and row["local_username"] is not None:
        raise ApiError(409, "飞书标识与本地账号冲突，已中止同步")
    fields = {
        key: values[key] for key in ("open_id", "union_id", "name", "avatar_url", "active", "inactive_reason")
    }
    if row is None:
        result = connection.execute(
            insert(users).values(
                user_id=values["user_id"], synced_at=now, created_at=now, updated_at=now, **fields
            )
        )
        return result.inserted_primary_key[0], True, True
    changed = any(row[key] != value for key, value in fields.items())
    connection.execute(
        update(users).where(users.c.id == row["id"]).values(synced_at=now, updated_at=now, **fields)
    )
    return row["id"], row["inactive_reason"] == DELETED, changed


def set_access_lines(connection, user_pk, lines, now):
    connection.execute(
        update(users)
        .where(users.c.id == user_pk)
        .values(access_lines=lines, access_revision=users.c.access_revision + 1, updated_at=now)
    )


def mark_deleted(connection, user_pk, now):
    connection.execute(
        update(users)
        .where(users.c.id == user_pk)
        .values(
            active=False,
            enabled=False,
            inactive_reason=DELETED,
            password_digest=None,
            temporary_until=None,
            access_lines=[],
            access_revision=users.c.access_revision + 1,
            business_lines=[],
            business_revision=users.c.business_revision + 1,
            updated_at=now,
        )
    )


def replace_departments(connection, user_pk, department_ids, now):
    """整体替换人员所属部门；返回是否有变化。"""
    current = departments_by_user(connection, [user_pk]).get(user_pk, set())
    if current == set(department_ids):
        return False
    connection.execute(delete(user_departments).where(user_departments.c.user_id == user_pk))
    for department_id in sorted(department_ids):
        connection.execute(
            insert(user_departments).values(
                user_id=user_pk, department_id=department_id, created_at=now, updated_at=now
            )
        )
    return True


def deactivate_except(connection, keep_pks, reason, now):
    """本次同步未出现的在用人员改为不可登录；返回人数。"""
    query = select(users.c.id).where(users.c.active.is_(True), users.c.local_username.is_(None))
    pks = [pk for pk in connection.execute(query).scalars() if pk not in keep_pks]
    if pks:
        connection.execute(
            update(users)
            .where(users.c.id.in_(pks))
            .values(active=False, inactive_reason=reason, updated_at=now)
        )
    return len(pks)


def replace_roles(connection, user_pk, roles, custom, actor, now):
    connection.execute(delete(user_roles).where(user_roles.c.user_id == user_pk))
    for role in roles:
        connection.execute(
            insert(user_roles).values(
                user_id=user_pk, role=role, granted_by=actor, created_at=now, updated_at=now
            )
        )
    connection.execute(update(users).where(users.c.id == user_pk).values(custom_roles=custom, updated_at=now))


def touch_login(connection, user_pk, now):
    connection.execute(update(users).where(users.c.id == user_pk).values(last_login_at=now))


def invalidate_credentials(connection, user_pk):
    connection.execute(
        update(users).where(users.c.id == user_pk).values(credential_revision=users.c.credential_revision + 1)
    )


def set_enabled(connection, user_pk, enabled, now):
    connection.execute(update(users).where(users.c.id == user_pk).values(enabled=enabled, updated_at=now))


def set_business_lines(connection, user_pk, lines, revision, now):
    result = connection.execute(
        update(users)
        .where(users.c.id == user_pk, users.c.business_revision == revision)
        .values(
            business_lines=lines,
            business_revision=revision + 1,
            updated_at=now,
        )
    )
    return result.rowcount == 1
