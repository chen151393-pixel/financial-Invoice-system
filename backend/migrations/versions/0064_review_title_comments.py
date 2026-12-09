"""回执及导入作业抬头说明与实体一致；不回填历史空抬头。"""

import sqlalchemy as sa
from alembic import op

revision = "0064_review_title_comments"
down_revision = "0063_settlement_field_comments"
branch_labels = None
depends_on = None

# 0059 已经在本机执行，保持旧迁移不变；只追加字段说明，不推测旧记录的抬头。
COLUMNS = {
    "review_customs_import_jobs": [
        ("title_id", 32, "导入抬头对应的柠檬云账套编号", "本批次选定的柠檬云账套编号；旧作业可为空"),
        ("title_name", 255, "导入时核实的账套抬头名称快照", "提交时经后端核实的抬头名称快照"),
    ],
    "review_customs_receipts": [
        ("title_id", 32, "导入抬头对应的柠檬云账套编号", "导入抬头对应的柠檬云账套编号；历史未设置为空"),
        ("title_name", 255, "导入时核实的账套抬头名称快照", "导入时经后端核实的账套抬头名称快照"),
    ],
}


def _apply(restore):
    context = op.get_context()
    if context.dialect.name != "mysql":
        return
    definitions = {}
    if not context.as_sql:
        inspector = sa.inspect(op.get_bind())
        for table, columns in COLUMNS.items():
            actual = {c["name"]: c for c in inspector.get_columns(table)}
            for name, *_ in columns:
                definitions[table, name] = actual[name]
    for table, columns in COLUMNS.items():
        for name, length, before, after in columns:
            actual = definitions.get((table, name))
            default = actual["default"] if actual else None
            op.alter_column(
                table,
                name,
                existing_type=actual["type"] if actual else sa.String(length),
                existing_nullable=actual["nullable"] if actual else True,
                existing_server_default=sa.text(default) if default is not None else None,
                comment=before if restore else after,
            )


def upgrade():
    _apply(False)


def downgrade():
    _apply(True)
