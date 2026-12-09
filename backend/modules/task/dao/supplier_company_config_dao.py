"""采购抬头配置的持久化；不决定继承、权限或通知行为。"""

from sqlalchemy import insert, select, update

from ..entity import supplier_company_configs as configs


def get(connection, supplier_id, company_id, *, lock=False):
    query = select(configs).where(configs.c.supplier_id == supplier_id, configs.c.company_id == company_id)
    if lock:
        query = query.with_for_update()
    row = connection.execute(query).mappings().first()
    return dict(row) if row else None


def by_suppliers(connection, supplier_ids=None):
    query = select(configs)
    if supplier_ids is not None:
        query = query.where(configs.c.supplier_id.in_(supplier_ids))
    return {
        (row["supplier_id"], row["company_id"]): dict(row) for row in connection.execute(query).mappings()
    }


def save(connection, supplier_id, company_id, revision, values, actor, now):
    fields = {**values, "updated_by": actor, "updated_at": now, "version": revision + 1}
    if revision == 0:
        connection.execute(
            insert(configs).values(supplier_id=supplier_id, company_id=company_id, created_at=now, **fields)
        )
        return True
    result = connection.execute(
        update(configs)
        .where(
            configs.c.supplier_id == supplier_id,
            configs.c.company_id == company_id,
            configs.c.version == revision,
        )
        .values(**fields)
    )
    return result.rowcount == 1
