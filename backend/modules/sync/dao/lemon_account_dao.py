"""本地账套目录读写，仅访问 sync 表，事务由调用方管理。"""

from datetime import UTC, datetime

from sqlalchemy import insert, select, update

from ..entity.lemon_account import lemon_accounts as table


def list_accounts(connection, scope):
    return [
        dict(row)
        for row in connection.execute(
            select(table).where(table.c.scope_key == scope).order_by(table.c.id)
        ).mappings()
    ]


def add(connection, scope, account, actor):
    connection.execute(insert(table).values(scope_key=scope, **account, imported_by=actor))


def change(connection, scope, account, actor):
    connection.execute(
        update(table)
        .where(table.c.scope_key == scope, table.c.asid == account["asid"])
        .values(**account, imported_by=actor, updated_at=datetime.now(UTC))
    )
