"""物流报关项来源行明细表：保留 PO/箱单行与报关项的多对一 / 多对多关系。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID, identifier, timestamps

revision = "0076_source_logistics_declaration_sources"
down_revision = "0075_source_purchase_business_line"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "source_logistics_declaration_sources",
        sa.Column("id", ID, primary_key=True, autoincrement=True, comment="本地自增主键"),
        sa.Column(
            "declaration_id",
            ID,
            sa.ForeignKey("source_logistics_declarations.id"),
            nullable=False,
            comment="物流来源主键",
        ),
        sa.Column("version_id", identifier(190), nullable=False, comment="所属最终版本 ID"),
        sa.Column("line_no", sa.String(40), nullable=False, comment="报关项序号 rows[].sequence"),
        sa.Column("po_line_id", identifier(190), nullable=False, comment="采购 PO 行稳定 ID"),
        sa.Column("packing_line_id", identifier(190), nullable=False, comment="箱单行稳定 ID"),
        sa.Column("purchase_order_no", sa.String(150), comment="供应商采购订单号"),
        sa.Column("custom_order_no", sa.String(150), comment="自定义订单号"),
        sa.Column("supplier", sa.String(255), comment="供应商名称原文"),
        sa.Column("sku_code", sa.String(150), comment="来源行 SKU"),
        sa.Column(
            "tax_included_unit_price",
            sa.Numeric(24, 8),
            comment="含税单价（人民币），不参与报关金额换算",
        ),
        sa.Column(
            "tax_included_amount",
            sa.Numeric(24, 6),
            comment="该 PO/箱单行全额含税金额，不参与报关金额换算",
        ),
        sa.Column("quantity", sa.Numeric(26, 8), comment="该 PO/箱单行总数量"),
        sa.Column("unit", sa.String(50), comment="该 PO/箱单行单位"),
        sa.Column("allocated_quantity", sa.Numeric(26, 8), comment="实际汇入本报关项的数量"),
        *timestamps(),
        sa.UniqueConstraint(
            "declaration_id", "packing_line_id", name="uq_source_logistics_source_packing"
        ),
        sa.Index("ix_source_logistics_source_po_line", "po_line_id"),
        sa.Index("ix_source_logistics_source_declaration", "declaration_id", "line_no"),
        comment="物流报关项与 PO/箱单行的来源分配；多对一 / 多对多关系",
    )


def downgrade():
    if (
        not op.get_context().as_sql
        and op.get_bind()
        .execute(
            sa.text("SELECT 1 FROM source_logistics_declaration_sources LIMIT 1")
        )
        .first()
    ):
        raise RuntimeError("来源行明细表已有数据，禁止降级删除")
    op.drop_table("source_logistics_declaration_sources")
