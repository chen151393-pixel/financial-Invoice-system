"""物流来源增加开票口径版本和摘要，非开票字段变化不再使审核与任务失效。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import identifier

revision = "0095_source_logistics_basis"
down_revision = "0094_review_margin_flags"
branch_labels = None
depends_on = None

TABLE = "source_logistics_declarations"
COLUMNS = (
    (
        "basis_version_id",
        190,
        "version_id",
        "开票口径版本：最近一次开票字段变化时的 returnVersionId，供审核与开票依据核对",
    ),
    (
        "basis_sha256",
        64,
        "content_sha256",
        "开票口径摘要：最近一次开票字段变化时的快照摘要，其他字段变化时保持不变",
    ),
)


def upgrade():
    offline = op.get_context().as_sql
    columns = (
        set() if offline else {column["name"] for column in sa.inspect(op.get_bind()).get_columns(TABLE)}
    )
    for name, length, _, comment in COLUMNS:
        if name not in columns:
            op.add_column(TABLE, sa.Column(name, identifier(length), comment=comment))
    # 取当前版本和摘要作为起点，既有审核与开票依据保存的正是这两个值，升级后继续有效。
    table = sa.table(TABLE, *(sa.column(name) for row in COLUMNS for name in (row[0], row[2])))
    op.execute(
        table.update()
        .where(sa.or_(*(table.c[name].is_(None) for name, _, _, _ in COLUMNS)))
        .values({name: table.c[current] for name, _, current, _ in COLUMNS})
    )
    with op.batch_alter_table(TABLE) as batch:
        for name, length, _, comment in COLUMNS:
            batch.alter_column(
                name, existing_type=identifier(length), existing_comment=comment, nullable=False
            )


def downgrade():
    for name, _, _, _ in COLUMNS:
        op.drop_column(TABLE, name)
