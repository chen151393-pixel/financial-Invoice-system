"""新增采购抬头印章配置。"""

import sqlalchemy as sa
from alembic import op
from backend.core.schema import identifier, table_options, timestamps
from sqlalchemy.dialects.mysql import MEDIUMBLOB

revision = "0082_source_contract_stamps"
down_revision = "0081_ecommerce_purchase_basis"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "source_contract_stamps",
        sa.Column("title", identifier(500), primary_key=True, comment="合同需方全称"),
        sa.Column(
            "content",
            sa.LargeBinary().with_variant(MEDIUMBLOB(), "mysql"),
            nullable=False,
            comment="PNG 印章",
        ),
        sa.Column("revision", sa.Integer, nullable=False, comment="配置版本"),
        sa.Column("updated_by", sa.String(255), nullable=False, comment="最近维护人"),
        *timestamps(),
        comment="采购合同印章配置",
        **table_options,
    )


def downgrade():
    if (
        op.get_context().as_sql
        or op.get_bind().execute(sa.text("SELECT 1 FROM source_contract_stamps LIMIT 1")).first()
    ):
        raise RuntimeError("已维护的采购合同印章不能降级删除")
    op.drop_table("source_contract_stamps")
