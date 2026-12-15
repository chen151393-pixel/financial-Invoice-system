"""本地账号凭证只在此模块读写，查询成员时排除密码摘要。"""

from sqlalchemy import insert, select, update

from ..entity import users


def available(connection):
    return (
        connection.scalar(
            select(users.c.id)
            .where(
                users.c.local_username.is_not(None),
                users.c.active.is_(True),
                users.c.password_digest.is_not(None),
            )
            .limit(1)
        )
        is not None
    )


def credentials(connection, username):
    return (
        connection.execute(
            select(
                users.c.id,
                users.c.user_id,
                users.c.password_digest,
                users.c.credential_revision,
                users.c.temporary_until,
            ).where(users.c.local_username == username)
        )
        .mappings()
        .first()
    )


def create(connection, identifier, username, name, lines, digest, expires, now):
    result = connection.execute(
        insert(users).values(
            user_id=identifier,
            name=name,
            local_username=username,
            credential_revision=1,
            password_digest=digest,
            temporary_until=expires,
            custom_roles=True,
            active=True,
            enabled=True,
            access_lines=lines,
            access_revision=1,
            synced_at=now,
            created_at=now,
            updated_at=now,
        )
    )
    return result.inserted_primary_key[0]


def change_password(connection, pk, digest, expires, now):
    connection.execute(
        update(users)
        .where(users.c.id == pk, users.c.local_username.is_not(None))
        .values(
            password_digest=digest,
            credential_revision=users.c.credential_revision + 1,
            temporary_until=expires,
            updated_at=now,
        )
    )
