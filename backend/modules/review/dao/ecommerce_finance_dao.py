"""财务审核以海关版本为主键，查询与追加均由调用方管理事务。"""

from sqlalchemy import insert, select

from ..entity.ecommerce_finance import finance_approvals as approvals


def by_approvals(connection, ids):
    if not ids:
        return {}
    query = select(approvals).where(approvals.c.customs_approval_id.in_(ids))
    return {row["customs_approval_id"]: row for row in connection.execute(query).mappings()}


def approve(connection, approval_id, token, owner, note, now):
    connection.execute(
        insert(approvals).values(
            customs_approval_id=approval_id,
            purchase_sha256=token,
            approved_by=owner,
            approved_at=now,
            note=note or None,
            created_at=now,
            updated_at=now,
        )
    )
