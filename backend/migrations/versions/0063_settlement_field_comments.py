"""结汇字段说明纠偏；只改备注，保留现有字段结构、约束及全部数据。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID, TIMESTAMP, identifier

revision = "0063_settlement_field_comments"
down_revision = "0062_source_logistics"
branch_labels = None
depends_on = None

# 冻结本次说明，不导入运行时实体，避免未来改实体倒改已执行迁移。
# 类型、可空与默认值供离线 SQL 使用；在线从目标库反射原定义，避免备注修复改变结构。
RECEIPTS = "settlement_bank_receipts"
BEFORE_TABLE = "银行收汇明细：境内美金账户收汇记录及其对应的实际客户（境外收货人）"
AFTER_TABLE = "银行收汇明细及实际客户（境外收货人），按收款主体与币种分别对账"
COLUMNS = {
    RECEIPTS: [
        (
            "receipt_date",
            sa.Date(),
            False,
            "收汇日期（银行入账日期）",
            "收汇日期，取导入表的交易日期，不另推算银行入账日",
        ),
        ("receipt_time", sa.Time(), True, "银行交易时间，取导入表交易时间", "银行交易时间，取导入表交易时间"),
        (
            "receiving_company",
            sa.String(200),
            False,
            "收汇抬头：我方收款主体，如上海毅鑫",
            "我方收款主体，取导入表的收款人名称",
        ),
        (
            "receiving_account",
            sa.String(200),
            True,
            "收款账户（境内美金账户）",
            "我方收款账户，取导入表的收款人账号，不限定币种",
        ),
        ("payer_name", sa.String(500), False, "付款人户名（银行流水原文）", "付款人户名（银行流水原文）"),
        (
            "payer_key",
            identifier(500),
            False,
            "付款人户名规范化名称；与 customer_key 不同即三方代付",
            "付款人户名规范化名称；与 customer_key 不同即三方代付",
        ),
        (
            "customer_name",
            sa.String(500),
            False,
            "实际客户，即境外收货人；取导入表格填写的值，与付款人户名不同时为三方代付",
            "实际客户，即境外收货人；取导入表格填写的值，与付款人户名不同时为三方代付",
        ),
        (
            "customer_key",
            identifier(500),
            False,
            "实际客户规范化名称，与海关回执境外收货人的规范化名称相等时归到同一收货人",
            "实际客户规范化名称，与海关回执境外收货人的规范化名称相等时归到同一收货人",
        ),
        ("currency", sa.String(20), False, "币种代码，如 USD", "交易货币的三字母大写币种代码，如 USD、EUR"),
        (
            "amount",
            sa.Numeric(24, 6),
            False,
            "收汇金额，与 currency 配套",
            "交易金额，与 currency 配套，按原币种记账，不换汇",
        ),
        ("reference", sa.String(200), True, "银行流水号", "银行流水号，源表未提供时为空"),
        (
            "source_row",
            sa.Integer(),
            True,
            "来源文件中的行号，便于核对",
            "导入来源的 Excel 行号，含表头，从 1 开始",
        ),
        (
            "updated_at",
            TIMESTAMP,
            False,
            "本地记录最后更新时间，UTC；由 DAO 更新",
            "本地记录最后更新时间，UTC；由 DAO 更新",
        ),
    ],
    "settlement_bills": [
        (
            "batch_id",
            ID,
            True,
            "所属结汇批次，指向 settlement_batches.id",
            "所属结汇批次，指向 settlement_batches.id；与单票报关单、直接收汇资料组三选一",
        ),
    ],
    "settlement_contracts": [
        (
            "batch_id",
            ID,
            True,
            "所属结汇批次，指向 settlement_batches.id",
            "所属结汇批次，指向 settlement_batches.id；与单票报关单、直接收汇资料组三选一",
        ),
    ],
}


def _apply(restore):
    context = op.get_context()
    if context.dialect.name != "mysql":
        return
    definitions = {}
    if not context.as_sql:
        inspector = sa.inspect(op.get_bind())
        # 所有目标列先反射成功才执行 DDL；缺表/缺列时停止，不补造结构。
        for table, columns in COLUMNS.items():
            actual = {c["name"]: c for c in inspector.get_columns(table)}
            for name, *_ in columns:
                definitions[table, name] = actual[name]
    for table, columns in COLUMNS.items():
        for name, type_, nullable, before, after in columns:
            actual = definitions.get((table, name))
            default = (
                actual["default"] if actual else ("CURRENT_TIMESTAMP(6)" if name == "updated_at" else None)
            )
            op.alter_column(
                table,
                name,
                existing_type=actual["type"] if actual else type_,
                existing_nullable=actual["nullable"] if actual else nullable,
                existing_server_default=sa.text(default) if default is not None else None,
                autoincrement=bool(actual.get("autoincrement")) if actual else False,
                comment=before if restore else after,
            )
    op.create_table_comment(RECEIPTS, BEFORE_TABLE if restore else AFTER_TABLE)


def upgrade():
    _apply(False)


def downgrade():
    # 仅恢复此前声明的说明，不删除列、不清空流水，也不恢复线上曾经漂移的文字。
    _apply(True)
