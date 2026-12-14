"""供应商（NS vendor）。"""

from sqlalchemy import Boolean, Column, Index, Integer, String, Table, UniqueConstraint, text

from backend.core.schema import ID, schema_metadata, table_options, timestamps

suppliers = Table(
    "source_suppliers",
    schema_metadata,
    Column(
        "id", ID, comment="本地自增主键；与 NS 内部 ID、单号分开保存", primary_key=True, autoincrement=True
    ),
    Column(
        "business_line",
        String(20),
        nullable=False,
        server_default="trade",
        comment="供应商所属业务线：trade 外贸、ecommerce 电商；同名主档独立",
    ),
    Column("revision", Integer, nullable=False, server_default=text("1"), comment="人工主档编辑版本"),
    Column(
        "updated_by",
        String(200),
        nullable=False,
        server_default="",
        comment="人工维护的认证操作者；NS 同步为空",
    ),
    Column("ns_account", String(100), comment="真实 NS 账套；手工电商主档为空", nullable=True),
    Column(
        "ns_internal_id",
        String(190),
        comment="NS 来源身份；与账套组合识别记录。公司身份可能带记录类型前缀",
        nullable=True,
    ),
    Column("name", String(255), comment="NS 供应商名称原文，用于对照发票销售方", nullable=False),
    Column("display_name", String(255), comment="NS 供应商的本地档案显示名称"),
    Column("display_name_normalized", String(255), comment="本地显示名称规范值，用于同业务线重名校验"),
    Column(
        "name_normalized",
        String(255),
        nullable=False,
        comment="规范化后的名称，用于搜索、比对，不代替原名展示",
    ),
    Column(
        "is_active",
        Boolean,
        comment="当前是否有效；停用保留历史记录，不物理删除",
        nullable=False,
        server_default=text("1"),
    ),
    *timestamps(),
    UniqueConstraint("ns_account", "ns_internal_id", name="uq_source_supplier_ns"),
    Index("ix_source_supplier_name", "ns_account", "name_normalized"),
    Index("ix_source_supplier_line_name", "business_line", "name_normalized"),
    comment="供应商（NS vendor）",
    **table_options,
)
