"""身份审计，只追加。"""

from sqlalchemy import insert, select

from ..entity import audit


def latest_detail(connection, action, target, actor):
    query = (
        select(audit.c.detail)
        .where(audit.c.action == action, audit.c.target == target, audit.c.actor == actor)
        .order_by(audit.c.id.desc())
        .limit(1)
    )
    return connection.scalar(query)


def add(connection, actor, action, target, detail, now):
    connection.execute(
        insert(audit).values(actor=actor, action=action, target=target, detail=detail, created_at=now)
    )
