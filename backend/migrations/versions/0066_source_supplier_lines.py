"""电商供应商独立手工建档；原 NS 供应商保持外贸身份与本地主键。"""

import sqlalchemy as sa
from alembic import op

revision = "0066_source_supplier_lines"
down_revision = "0065_source_logistics_lookup"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("source_suppliers") as batch:
        batch.add_column(
            sa.Column(
                "business_line",
                sa.String(20),
                nullable=False,
                server_default="trade",
                comment="供应商所属业务线：trade 外贸、ecommerce 电商；同名主档独立",
            )
        )
        batch.add_column(
            sa.Column(
                "revision",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("1"),
                comment="人工主档编辑版本",
            )
        )
        batch.add_column(
            sa.Column(
                "updated_by",
                sa.String(200),
                nullable=False,
                server_default="",
                comment="人工维护的认证操作者；NS 同步为空",
            )
        )
        batch.alter_column(
            "ns_account",
            existing_type=sa.String(100),
            nullable=True,
            comment="真实 NS 账套；手工电商主档为空",
        )
        batch.alter_column("ns_internal_id", existing_type=sa.String(190), nullable=True)
        batch.create_index("ix_source_supplier_line_name", ["business_line", "name_normalized"])


def downgrade():
    connection = op.get_bind()
    # 分工读取已依赖业务归属列，先保护既有人员历史，避免降级到旧保护点前留下半套结构。
    if connection.execute(sa.text("SELECT COUNT(*) FROM task_supplier_owners")).scalar():
        raise RuntimeError("供应商人员分工历史已有数据，禁止自动降级删除，请先人工确认")
    if connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM source_suppliers WHERE business_line <> 'trade' "
            "OR ns_account IS NULL OR ns_internal_id IS NULL OR revision <> 1 OR updated_by <> ''"
        )
    ).scalar():
        raise RuntimeError("电商主档可能已被人员分工和群配置引用，禁止自动降级删除数据")
    # 仅未产生人工主档及分工历史时恢复原结构，不删除供应商或配置记录。
    with op.batch_alter_table("source_suppliers") as batch:
        batch.drop_index("ix_source_supplier_line_name")
        batch.alter_column(
            "ns_account",
            existing_type=sa.String(100),
            nullable=False,
            comment="NS 账套标识，用于隔离正式、沙箱等来源",
        )
        batch.alter_column("ns_internal_id", existing_type=sa.String(190), nullable=False)
        batch.drop_column("updated_by")
        batch.drop_column("revision")
        batch.drop_column("business_line")
