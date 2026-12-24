"""回签合同：每张子采购单最多一份有效合同，保留撤销历史。"""

from sqlalchemy import CHAR, CheckConstraint, Column, SmallInteger, String, Table, UniqueConstraint

from backend.core.schema import ID, schema_metadata, table_options, timestamps

signed_contracts = Table(
    "task_signed_contracts",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="回签合同记录主键"),
    Column(
        "purchase_order_id", ID, nullable=False, comment="子采购单本地主键，指向 source_purchase_orders.id"
    ),
    Column("customs_declaration_id", ID, comment="外贸 NS 报关单本地主键"),
    Column("logistics_declaration_id", ID, comment="电商物流报关单本地主键"),
    Column("order_no", String(150), nullable=False, comment="子采购单号"),
    Column("original_filename", String(255), nullable=False, comment="上传时的原文件名"),
    Column("filename", String(255), nullable=False, comment="归档文件名"),
    Column("sha256", CHAR(64), nullable=False, comment="文件内容摘要，用于防止静默覆盖"),
    Column("archive_path", String(2048), nullable=False, comment="共享盘路径；文件正文不存数据库"),
    Column("uploaded_by", String(200), nullable=False, comment="上传的认证身份"),
    Column("active", SmallInteger, server_default="1", comment="有效为 1，撤销后置空"),
    *timestamps(),
    CheckConstraint(
        "(customs_declaration_id IS NULL) <> (logistics_declaration_id IS NULL)",
        name="ck_task_signed_origin",
    ),
    CheckConstraint("active IS NULL OR active = 1", name="ck_signed_active"),
    UniqueConstraint("purchase_order_id", "active", name="uq_signed_active_order"),
    comment="回签合同上传记录，按子采购单一份，不保存文件正文",
    **table_options,
)
