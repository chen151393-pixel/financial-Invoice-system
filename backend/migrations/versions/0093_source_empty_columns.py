"""移除两列从未被正式流程使用的空字段，检测到数据时拒绝迁移。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import ID

revision = "0093_source_empty_columns"
down_revision = "0092_matching_invoice_index"
branch_labels = None
depends_on = None

PARENT = "source_parent_orders"
LINE = "source_purchase_order_lines"
FK = "fk_source_purchase_line_parent"


def upgrade():
    names = ((PARENT, "source_status"), (LINE, "parent_line_id"))
    affected = set(names)
    drop_fk = True
    if op.get_context().as_sql:
        op.execute("-- 仅供审阅：实际升级须在线确认两列为空")
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        affected = {
            (table_name, column_name)
            for table_name, column_name in names
            if any(column["name"] == column_name for column in inspector.get_columns(table_name))
        }
        drop_fk = any(key["name"] == FK for key in inspector.get_foreign_keys(LINE))
        # 两列都通过检查才执行 DDL。MySQL 中断后重试时跳过已完成的操作。
        for table_name, column_name in sorted(affected):
            table = sa.table(table_name, sa.column(column_name))
            if bind.scalar(sa.select(1).select_from(table).where(table.c[column_name].is_not(None)).limit(1)):
                raise RuntimeError(f"{table_name}.{column_name} 存在历史值，已停止清理，请先核实用途")
    if (LINE, "parent_line_id") in affected:
        with op.batch_alter_table(LINE) as batch:
            if drop_fk:
                batch.drop_constraint(FK, type_="foreignkey")
            batch.drop_column("parent_line_id")
    if (PARENT, "source_status") in affected:
        op.drop_column(PARENT, "source_status")


def downgrade():
    op.add_column(
        PARENT,
        sa.Column("source_status", sa.String(100), comment="NS 原始业务状态，与本系统审核、任务状态分开"),
    )
    with op.batch_alter_table(LINE) as batch:
        batch.add_column(
            sa.Column("parent_line_id", ID, comment="母采购行本地主键，指向 source_parent_order_lines.id")
        )
        batch.create_foreign_key(FK, "source_parent_order_lines", ["parent_line_id"], ["id"])
