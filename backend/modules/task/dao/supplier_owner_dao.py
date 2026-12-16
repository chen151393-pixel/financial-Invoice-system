"""单表人员分工历史；最新记录 ID 兼作并发版本，不保存重复版本字段。"""

from sqlalchemy import func, insert, select

from ..entity import supplier_owners
from ..policy.supplier_assignment_policy import active_owner_at


def records(connection, supplier_id=None):
    query = select(supplier_owners)
    if supplier_id is not None:
        query = query.where(supplier_owners.c.supplier_id == supplier_id)
    return [
        dict(row)
        for row in connection.execute(
            query.order_by(supplier_owners.c.effective_date, supplier_owners.c.id)
        ).mappings()
    ]


def pair(connection, supplier_id, purchase_title=None):
    record_id = connection.execute(
        select(func.max(supplier_owners.c.id)).where(
            supplier_owners.c.supplier_id == supplier_id,
            supplier_owners.c.purchase_title == purchase_title,
        )
    ).scalar()
    return {"revision": record_id} if record_id is not None else None


def title_records(connection, supplier_id, purchase_title):
    query = select(supplier_owners).where(
        supplier_owners.c.supplier_id == supplier_id, supplier_owners.c.purchase_title == purchase_title
    )
    return [dict(row) for row in connection.execute(query).mappings()]


def append(connection, supplier_id, values, now, *, purchase_title=None):
    return connection.execute(
        insert(supplier_owners).values(
            supplier_id=supplier_id, company_id=None, purchase_title=purchase_title, created_at=now, **values
        )
    ).inserted_primary_key[0]


def effective(connection, supplier_id, day, purchase_title=None):
    if purchase_title:
        return active_owner_at(title_records(connection, supplier_id, purchase_title), day)
    query = (
        select(supplier_owners)
        .where(
            supplier_owners.c.supplier_id == supplier_id,
            supplier_owners.c.effective_date <= day,
            supplier_owners.c.purchase_title == purchase_title,
        )
        .order_by(supplier_owners.c.effective_date.desc(), supplier_owners.c.id.desc())
        .limit(1)
    )
    row = connection.execute(query).mappings().first()
    return dict(row) if row else None
