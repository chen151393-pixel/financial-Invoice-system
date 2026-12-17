"""用独立字段保存财务列表的申报幅度和单位异常标记。"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0094_review_margin_flags"
down_revision = "0093_source_empty_columns"
branch_labels = None
depends_on = None

TABLE = "review_declaration_snapshots"
BATCH_SIZE = 1000
COLUMNS = (
    ("margin_negative", "negative", "独立统计：报关行采购单价超出人民币容差；空值兼容旧快照写入"),
    ("unit_mismatch", "unit_mismatch", "独立统计：报关单位与原始采购单位不一致；空值兼容旧快照写入"),
)


def _flag(table, status, *, mysql):
    lines = sa.func.json_extract(table.c.payload, "$.customsLines")
    if mysql:
        return sa.func.coalesce(sa.func.json_contains(lines, json.dumps({"marginStatus": status})), 0)
    entries = sa.func.json_each(lines).table_valued("value", joins_implicitly=True)
    return (
        sa.select(1)
        .select_from(entries)
        .where(sa.func.json_extract(entries.c.value, "$.marginStatus") == status)
        .correlate(table)
        .exists()
    )


def upgrade():
    bind = op.get_bind()
    offline = op.get_context().as_sql
    columns = {column["name"] for column in sa.inspect(bind).get_columns(TABLE)} if not offline else set()
    for name, _, comment in COLUMNS:
        if name not in columns:
            op.add_column(TABLE, sa.Column(name, sa.Boolean(), comment=comment))
    table = sa.table(
        TABLE, sa.column("id"), sa.column("payload"), *(sa.column(name) for name, _, _ in COLUMNS)
    )
    update = table.update().values(
        {name: _flag(table, status, mysql=bind.dialect.name == "mysql") for name, status, _ in COLUMNS}
    )
    if offline:
        op.execute(update)
        return
    after = 0
    while True:
        ids = list(
            bind.scalars(
                sa.select(table.c.id).where(table.c.id > after).order_by(table.c.id).limit(BATCH_SIZE)
            )
        )
        if not ids:
            break
        bind.execute(update.where(table.c.id > after, table.c.id <= ids[-1]))
        after = ids[-1]


def downgrade():
    for name, _, _ in COLUMNS:
        op.drop_column(TABLE, name)
