"""海关审核版本查询与保存；事务由用例管理。"""

from sqlalchemy import insert, select

from ..entity.customs_approval import customs_approvals
from ..entity.customs_receipt import customs_receipts


def approved_current_receipts(connection):
    """只返回仍对应当前回执版本的审核引用，由服务核实当前 NS 来源。"""
    query = select(
        customs_receipts.c.declaration_no,
        customs_receipts.c.match_result,
        customs_receipts.c.title_name,
        customs_approvals.c.customs_declaration_id,
        customs_approvals.c.source_sha256,
    ).select_from(
        customs_approvals.join(
            customs_receipts,
            (customs_approvals.c.receipt_id == customs_receipts.c.id)
            & (customs_approvals.c.receipt_revision == customs_receipts.c.revision)
            & (customs_approvals.c.receipt_sha256 == customs_receipts.c.content_sha256),
        )
    )
    return list(connection.execute(query).mappings())


def current(connection, head, declaration_id, source_sha256):
    query = select(customs_approvals).where(
        customs_approvals.c.receipt_id == head["id"],
        customs_approvals.c.receipt_revision == head["revision"],
        customs_approvals.c.receipt_sha256 == head["content_sha256"],
        customs_approvals.c.customs_declaration_id == declaration_id,
        customs_approvals.c.source_sha256 == source_sha256,
    )
    row = connection.execute(query).mappings().first()
    return dict(row) if row else None


def current_by_ids(connection, approval_ids):
    """{审核 ID: {来源主键, 来源摘要}}；只保留仍对应当前回执版本的审核。"""
    wanted = sorted({int(value) for value in approval_ids if value})
    if not wanted:
        return {}
    query = (
        select(
            customs_approvals.c.id,
            customs_approvals.c.customs_declaration_id.label("declaration_id"),
            customs_approvals.c.source_sha256,
            customs_approvals.c.receipt_id,
            customs_approvals.c.approved_by,
            customs_approvals.c.approved_at,
            customs_receipts.c.declaration_no,
        )
        .select_from(
            customs_approvals.join(
                customs_receipts,
                (customs_approvals.c.receipt_id == customs_receipts.c.id)
                & (customs_approvals.c.receipt_revision == customs_receipts.c.revision)
                & (customs_approvals.c.receipt_sha256 == customs_receipts.c.content_sha256),
            )
        )
        .where(customs_approvals.c.id.in_(wanted))
    )
    return {row["id"]: dict(row) for row in connection.execute(query).mappings()}


def approve(connection, values, now):
    return connection.execute(
        insert(customs_approvals).values(**values, approved_at=now, created_at=now, updated_at=now)
    ).inserted_primary_key[0]


def for_receipts(connection, receipt_ids):
    if not receipt_ids:
        return []
    query = select(customs_approvals).where(customs_approvals.c.receipt_id.in_(receipt_ids))
    return list(connection.execute(query).mappings())
