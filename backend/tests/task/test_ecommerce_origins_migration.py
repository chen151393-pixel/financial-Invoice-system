"""明确电商来源身份的迁移保留既有任务、明细和唯一性保护。"""

from alembic import command
from backend.manage import SCHEMA_INI, _config
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import text

INITIAL_REVISION = "0079_source_logistics_po_line_nullable"


def test_migration_preserves_trade_and_moves_ecommerce_references(schema_engine):
    with schema_engine.begin() as connection:
        for identity, business in ((1, "trade"), (2, "ecommerce")):
            connection.execute(
                text(
                    "INSERT INTO task_tasks (id,review_id,business_line,ns_account,customs_declaration_id,group_key,status) "
                    "VALUES (:id,10,:business,'scope',20,:key,'notify_pending')"
                ),
                {"id": identity, "business": business, "key": str(identity) * 64},
            )
            connection.execute(
                text(
                    "INSERT INTO task_lines (task_id,review_line_id,purchase_order_id,purchase_line_id) "
                    "VALUES (:id,30,:id,:id)"
                ),
                {"id": identity},
            )
    command.upgrade(_config(SCHEMA_INI, schema_engine.url.render_as_string(hide_password=False)), "head")
    with schema_engine.connect() as connection:
        rows = connection.execute(text("SELECT * FROM task_tasks ORDER BY id")).mappings().all()
        assert (rows[0]["review_id"], rows[0]["customs_declaration_id"], rows[0]["ns_account"]) == (
            10,
            20,
            "scope",
        )
        assert rows[0]["customs_approval_id"] is None
        assert (
            rows[1]["customs_approval_id"],
            rows[1]["logistics_declaration_id"],
            rows[1]["source_scope"],
        ) == (10, 20, "scope")
        assert rows[1]["review_id"] is rows[1]["customs_declaration_id"] is rows[1]["ns_account"] is None
        lines = connection.execute(text("SELECT * FROM task_lines ORDER BY id")).mappings().all()
        assert lines[0]["review_line_id"] == 30 and lines[1]["review_line_id"] is None
        assert [row["active_purchase_line_id"] for row in lines] == [1, 2]
