"""空列清理的升级、数据保护和降级。"""

import pytest
from alembic import command
from backend.manage import SCHEMA_INI, _config
from backend.tests.test_schema_baseline import insert, purchase_line
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import inspect, text

INITIAL_REVISION = "0092_matching_invoice_index"
TARGET = "0093_source_empty_columns"


def find_column(engine, table, name):
    return name in {item["name"] for item in inspect(engine).get_columns(table)}


def test_source_cleanup_requires_empty_fields_and_restores_schema(schema_engine):
    engine = schema_engine
    config = _config(SCHEMA_INI, engine.url.render_as_string(hide_password=False))
    with engine.begin() as db:
        parent = insert(
            db,
            "source_parent_orders",
            ns_account="fixture",
            ns_internal_id="PO1",
            ns_record_type="purchaseOrder",
            source_status="historic",
            synced_at="2026-12-01 00:00:00",
        )
        _, line = purchase_line(db)
    with pytest.raises(RuntimeError, match="source_status"):
        command.upgrade(config, TARGET)
    assert find_column(engine, "source_parent_orders", "source_status")
    assert find_column(engine, "source_purchase_order_lines", "parent_line_id")

    with engine.begin() as db:
        db.execute(
            text("UPDATE source_parent_orders SET source_status = NULL WHERE id = :id"), {"id": parent}
        )
        parent_line = insert(
            db,
            "source_parent_order_lines",
            parent_order_id=parent,
            source_line_key="parent-line",
        )
        db.execute(
            text("UPDATE source_purchase_order_lines SET parent_line_id = :parent WHERE id = :id"),
            {"id": line, "parent": parent_line},
        )
    with pytest.raises(RuntimeError, match="parent_line_id"):
        command.upgrade(config, TARGET)
    assert find_column(engine, "source_parent_orders", "source_status")
    with engine.begin() as db:
        db.execute(
            text("UPDATE source_purchase_order_lines SET parent_line_id = NULL WHERE id = :id"), {"id": line}
        )

    command.upgrade(config, TARGET)
    assert not find_column(engine, "source_parent_orders", "source_status")
    assert not find_column(engine, "source_purchase_order_lines", "parent_line_id")
    with engine.connect() as db:
        assert (
            db.scalar(text("SELECT COUNT(*) FROM source_purchase_order_lines WHERE id = :id"), {"id": line})
            == 1
        )

    command.downgrade(config, INITIAL_REVISION)
    assert find_column(engine, "source_parent_orders", "source_status")
    assert find_column(engine, "source_purchase_order_lines", "parent_line_id")
    assert "fk_source_purchase_line_parent" in {
        key["name"] for key in inspect(engine).get_foreign_keys("source_purchase_order_lines")
    }
