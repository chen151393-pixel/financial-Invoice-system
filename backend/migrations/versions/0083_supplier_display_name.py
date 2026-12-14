"""为 NS 供应商保存独立的本地档案显示名称。"""

import sqlalchemy as sa
from alembic import op

revision = "0083_supplier_display_name"
down_revision = "0082_source_contract_stamps"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_context().dialect.name == "mysql":
        op.execute(
            "ALTER TABLE source_suppliers "
            "ADD COLUMN display_name VARCHAR(255) NULL COMMENT 'NS 供应商的本地档案显示名称', "
            "ADD COLUMN display_name_normalized VARCHAR(255) NULL COMMENT '本地显示名称规范值，用于同业务线重名校验'"
        )
        return
    op.add_column(
        "source_suppliers",
        sa.Column("display_name", sa.String(255), comment="NS 供应商的本地档案显示名称"),
    )
    op.add_column(
        "source_suppliers",
        sa.Column(
            "display_name_normalized", sa.String(255), comment="本地显示名称规范值，用于同业务线重名校验"
        ),
    )


def downgrade():
    if (
        op.get_context().as_sql
        or op.get_bind()
        .execute(sa.text("SELECT 1 FROM source_suppliers WHERE display_name IS NOT NULL LIMIT 1"))
        .first()
    ):
        raise RuntimeError("已有人工维护的供应商显示名称，不能降级删除")
    if op.get_context().dialect.name == "mysql":
        op.execute(
            "ALTER TABLE source_suppliers DROP COLUMN display_name_normalized, DROP COLUMN display_name"
        )
        return
    op.drop_column("source_suppliers", "display_name_normalized")
    op.drop_column("source_suppliers", "display_name")
