"""物流每日检查计划表访问。"""

from sqlalchemy import insert, select, update

from ..entity.logistics_plan import logistics_plans as plans


def get(connection, scope, lock=False):
    query = select(plans).where(plans.c.scope_key == scope)
    return connection.execute(query.with_for_update() if lock else query).mappings().first()


def save(connection, scope, previous, values):
    if previous:
        connection.execute(update(plans).where(plans.c.scope_key == scope).values(**values))
    else:
        connection.execute(insert(plans).values(scope_key=scope, **values))
