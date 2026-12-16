"""电商财务审核只引用同一模块内不可变的海关审核版本。"""

from sqlalchemy import CHAR, Column, ForeignKey, String, Table

from backend.core.schema import ID, TIMESTAMP, schema_metadata, table_options, timestamps

finance_approvals = Table(
    "review_ecommerce_finance_approvals",
    schema_metadata,
    Column(
        "customs_approval_id",
        ID,
        ForeignKey("review_customs_approvals.id"),
        primary_key=True,
        autoincrement=False,
        comment="当前海关审核版本，每次限一次财务通过",
    ),
    Column("purchase_sha256", CHAR(64), nullable=False, comment="整单采购及物流版本摘要"),
    Column("approved_by", String(190), nullable=False, comment="财务审核人认证身份"),
    Column("approved_at", TIMESTAMP, nullable=False, comment="财务审核时间，UTC"),
    Column("note", String(300), comment="财务审核说明"),
    *timestamps(),
    comment="电商财务审核不可变记录",
    **table_options,
)
