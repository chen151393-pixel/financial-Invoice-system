"""物流报关项汇入的 PO/箱单行明细；稳定 ID 来自上游，不按品名关联。"""

from sqlalchemy import Column, ForeignKey, Index, Numeric, String, Table, UniqueConstraint

from backend.core.schema import ID, identifier, schema_metadata, table_options, timestamps

logistics_declaration_sources = Table(
    "source_logistics_declaration_sources",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="本地自增主键"),
    Column(
        "declaration_id",
        ID,
        ForeignKey("source_logistics_declarations.id"),
        nullable=False,
        comment="物流来源主键",
    ),
    Column("version_id", identifier(190), nullable=False, comment="所属最终版本 ID"),
    Column("line_no", String(40), nullable=False, comment="报关项序号 rows[].sequence"),
    Column("po_line_id", identifier(190), comment="采购 PO 行稳定 ID；上游可选，缺失为 NULL"),
    Column("packing_line_id", identifier(190), nullable=False, comment="箱单行稳定 ID"),
    Column("purchase_order_no", String(150), comment="供应商采购订单号"),
    Column("custom_order_no", String(150), comment="自定义订单号"),
    Column("supplier", String(255), comment="供应商名称原文"),
    Column("sku_code", String(150), comment="来源行 SKU"),
    Column(
        "tax_included_unit_price",
        Numeric(24, 8),
        comment="含税单价（人民币），不参与报关金额换算",
    ),
    Column(
        "tax_included_amount",
        Numeric(24, 6),
        comment="该 PO/箱单行全额含税金额，不参与报关金额换算",
    ),
    Column("quantity", Numeric(26, 8), comment="该 PO/箱单行总数量"),
    Column("unit", String(50), comment="该 PO/箱单行单位"),
    Column("allocated_quantity", Numeric(26, 8), comment="实际汇入本报关项的数量"),
    *timestamps(),
    UniqueConstraint("declaration_id", "packing_line_id", name="uq_source_logistics_source_packing"),
    Index("ix_source_logistics_source_po_line", "po_line_id"),
    Index("ix_source_logistics_source_declaration", "declaration_id", "line_no"),
    comment="物流报关项与 PO/箱单行的来源分配；多对一 / 多对多关系",
    **table_options,
)
