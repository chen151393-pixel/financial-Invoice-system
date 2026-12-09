"""银行收汇明细：由银行流水表格导入，按收款主体与币种分别对账。

实际客户（境外收货人）取导入表格中填写的值，系统不维护付款人与客户的对应关系；
付款人户名与实际客户不同即三方代付，只作标记，不影响归属。
直接收汇明细（总账）按 customer_key 把收汇归到对应的境外收货人。
"""

from sqlalchemy import CHAR, Column, Date, Index, Integer, Numeric, String, Table, Time

from backend.core.schema import ID, TIMESTAMP, identifier, schema_metadata, table_options, timestamps

settlement_bank_receipts = Table(
    "settlement_bank_receipts",
    schema_metadata,
    Column("id", ID, primary_key=True, autoincrement=True, comment="银行收汇记录本地主键"),
    Column("receipt_date", Date, nullable=False, comment="收汇日期，取导入表的交易日期，不另推算银行入账日"),
    Column("receipt_time", Time, comment="银行交易时间，取导入表交易时间"),
    Column("receiving_company", String(200), nullable=False, comment="我方收款主体，取导入表的收款人名称"),
    Column("receiving_account", String(200), comment="我方收款账户，取导入表的收款人账号，不限定币种"),
    Column("payer_name", String(500), nullable=False, comment="付款人户名（银行流水原文）"),
    Column(
        "payer_key",
        identifier(500),
        nullable=False,
        comment="付款人户名规范化名称；与 customer_key 不同即三方代付",
    ),
    Column(
        "customer_name",
        String(500),
        nullable=False,
        comment="实际客户，即境外收货人；取导入表格填写的值，与付款人户名不同时为三方代付",
    ),
    Column(
        "customer_key",
        identifier(500),
        nullable=False,
        comment="实际客户规范化名称，与海关回执境外收货人的规范化名称相等时归到同一收货人",
    ),
    Column("currency", String(20), nullable=False, comment="交易货币的三字母大写币种代码，如 USD、EUR"),
    Column(
        "amount", Numeric(24, 6), nullable=False, comment="交易金额，与 currency 配套，按原币种记账，不换汇"
    ),
    Column("reference", String(200), comment="银行流水号，源表未提供时为空"),
    Column("source_file", String(255), comment="导入来源文件名"),
    Column("source_row", Integer, comment="导入来源的 Excel 行号，含表头，从 1 开始"),
    Column("import_key", CHAR(64), comment="银行流水导入去重摘要，历史记录可为空"),
    Column("imported_by", String(190), nullable=False, comment="导入人（认证身份）"),
    Column("imported_at", TIMESTAMP, nullable=False, comment="导入时间，UTC"),
    *timestamps(),
    Index("ix_settlement_bank_receipt_date", "receipt_date"),
    Index("ix_settlement_bank_receipt_customer", "customer_key", "currency"),
    Index("uq_settlement_bank_receipt_import_key", "import_key", unique=True),
    comment="银行收汇明细及实际客户（境外收货人），按收款主体与币种分别对账",
    **table_options,
)
