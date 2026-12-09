"""按真实报关号核实跨系统来源；仅增加索引，不修改或删除资料。"""

from alembic import op

revision = "0065_source_logistics_lookup"
down_revision = "0064_review_title_comments"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_source_logistics_number", "source_logistics_declarations", ["declaration_no", "is_active"]
    )


def downgrade():
    op.drop_index("ix_source_logistics_number", table_name="source_logistics_declarations")
