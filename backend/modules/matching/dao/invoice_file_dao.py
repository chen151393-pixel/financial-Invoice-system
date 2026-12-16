"""发票文件记录：只访问 matching_invoice_files，不写文件、不判断发票能否归档。"""

from sqlalchemy import insert, select

from ..entity import invoice_files


def get(connection, invoice_id, target, *, lock=False):
    line, declaration_id = target
    origin = (
        invoice_files.c.logistics_declaration_id
        if line == "ecommerce"
        else invoice_files.c.customs_declaration_id
    )
    query = select(invoice_files).where(
        invoice_files.c.invoice_id == invoice_id,
        origin == declaration_id,
    )
    if lock:
        query = query.with_for_update()
    row = connection.execute(query).mappings().first()
    return dict(row) if row else None


def insert_file(connection, values, now):
    connection.execute(insert(invoice_files).values(created_at=now, updated_at=now, **values))


def by_scope(connection, invoice_ids, declaration_ids, logistics_ids):
    if not invoice_ids or not (declaration_ids or logistics_ids):
        return []
    query = select(invoice_files).where(
        invoice_files.c.invoice_id.in_(sorted(set(invoice_ids))),
        invoice_files.c.customs_declaration_id.in_(declaration_ids)
        | invoice_files.c.logistics_declaration_id.in_(logistics_ids),
    )
    return [dict(row) for row in connection.execute(query.order_by(invoice_files.c.id)).mappings()]
