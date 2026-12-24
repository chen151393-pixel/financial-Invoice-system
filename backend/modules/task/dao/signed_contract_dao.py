"""回签合同记录：只访问 task_signed_contracts，不写文件、不决定任务状态。"""

from sqlalchemy import insert, select, update

from ..entity import signed_contracts


def by_orders(connection, order_ids):
    if not order_ids:
        return {}
    query = select(signed_contracts).where(
        signed_contracts.c.purchase_order_id.in_(order_ids), signed_contracts.c.active == 1
    )
    return {row["purchase_order_id"]: dict(row) for row in connection.execute(query).mappings()}


def saved_orders(connection, order_ids):
    if not order_ids:
        return set()
    query = select(signed_contracts.c.purchase_order_id).where(
        signed_contracts.c.purchase_order_id.in_(order_ids), signed_contracts.c.active == 1
    )
    return set(connection.execute(query).scalars())


def latest(connection, order_id, *, lock=False):
    query = (
        select(signed_contracts)
        .where(signed_contracts.c.purchase_order_id == order_id)
        .order_by(signed_contracts.c.id.desc())
        .limit(1)
    )
    if lock:
        query = query.with_for_update()
    row = connection.execute(query).mappings().first()
    return dict(row) if row else None


def revoke(connection, contract_id, now):
    return connection.execute(
        update(signed_contracts)
        .where(signed_contracts.c.id == contract_id, signed_contracts.c.active == 1)
        .values(active=None, updated_at=now)
    ).rowcount


def insert_contract(connection, values, now):
    connection.execute(insert(signed_contracts).values(created_at=now, updated_at=now, **values))
