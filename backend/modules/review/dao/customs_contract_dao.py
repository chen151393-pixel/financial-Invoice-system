"""同一查询读取当前海关回执版本及合同所需商品行，不读取 NS 型号。"""

from sqlalchemy import and_, select

from ..entity.customs_approval import customs_approvals as approvals
from ..entity.customs_receipt import customs_receipt_lines as lines
from ..entity.customs_receipt import customs_receipts as receipts


def current_rows(connection, declaration_no, source_sha256):
    query = (
        select(
            receipts.c.id.label("head_id"),
            receipts.c.revision.label("head_revision"),
            receipts.c.ns_declaration_id,
            receipts.c.match_result,
            approvals.c.id.label("approval_id"),
            lines.c.item_no,
            lines.c.name,
            lines.c.specification,
            lines.c.contract_no,
            lines.c.deal_quantity,
            lines.c.deal_unit,
        )
        .select_from(
            receipts.outerjoin(
                lines,
                and_(receipts.c.id == lines.c.receipt_id, receipts.c.revision == lines.c.revision),
            ).outerjoin(
                approvals,
                and_(
                    approvals.c.receipt_id == receipts.c.id,
                    approvals.c.receipt_revision == receipts.c.revision,
                    approvals.c.receipt_sha256 == receipts.c.content_sha256,
                    approvals.c.customs_declaration_id == receipts.c.ns_declaration_id,
                    approvals.c.source_sha256 == source_sha256,
                ),
            )
        )
        .where(receipts.c.declaration_no == declaration_no)
        .order_by(lines.c.item_no)
    )
    return [dict(row) for row in connection.execute(query).mappings()]
