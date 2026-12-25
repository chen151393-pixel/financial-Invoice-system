"""中文备注迁移：真实 MySQL 验证结构、数据、生成列及降级恢复。"""

import importlib
import re
from io import StringIO
from pathlib import Path
from uuid import uuid4

from alembic import command
from backend.core.schema import schema_metadata
from backend.manage import SCHEMA_INI, _config
from backend.tests.test_schema_baseline import NOW, insert, purchase_line
from backend.tests.test_schema_baseline import TABLES as ALL_TABLES
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import inspect, text

TABLES = ALL_TABLES - {
    # 0060—0062 新增的目录与物流持久表，不属于本测试固定停留的 0015 结构。
    "sync_lemon_accounts",
    "sync_logistics_jobs",
    "sync_logistics_pages",
    "sync_logistics_plans",
    "source_logistics_declarations",
    "source_logistics_versions",
    # 0076、0082、0084 才增加的来源表，仍由下方最新实体备注完整性用例覆盖。
    "source_logistics_declaration_sources",
    "source_contract_stamps",
    "source_logistics_checks",
    "settlement_consignees",  # 0058 新增，不属于本测试停留的 0009—0015 结构
    "settlement_hk_slips",
    "settlement_document_groups",
    "settlement_document_group_items",
    "task_supplier_owners",
    "writeback_tasks",
    "writeback_plans",
    "writeback_audit",
    "writeback_invoice_guards",
    "writeback_requests",
    "writeback_target_locks",
    "sync_lemon_bindings",
    "sync_lemon_runs",
    "sync_ns_runs",
    "sync_ns_plans",
    "sync_lemon_plans",
    "sync_lemon_jobs",
    "task_external_groups",
    "task_wecom_directories",
    "task_wecom_directory_groups",
    "task_group_imports",
    "task_contract_jobs",
    "task_notification_deliveries",
    "task_notification_group_guards",
    "task_supplier_settings",
    "task_declaration_documents",
    "task_signed_contracts",
    "task_signed_upload_jobs",
    "source_sales_orders",
    "matching_invoice_files",
    "matching_invoice_archive_jobs",
    "review_calculation_jobs",
    "review_declaration_snapshots",
    "review_snapshot_suppliers",
    "review_customs_receipts",
    "review_customs_receipt_lines",
    "review_customs_approvals",
    "review_ecommerce_finance_approvals",
    # 0057 才新增的导入任务表，不属于本测试停留的 0015 结构。
    "review_customs_import_jobs",
    "identity_departments",
    "identity_sync_scopes",
    "identity_department_roles",
    "identity_users",
    "identity_user_departments",
    "identity_user_roles",
    "identity_login_flows",
    "identity_sync_runs",
    "identity_audit",
    "identity_directory_previews",
    "identity_user_sync_scopes",
    "identity_role_pages",
    "settlement_batches",
    "settlement_batch_items",
    "settlement_bills",
    "settlement_contracts",
    "settlement_parties",
    "settlement_bank_receipts",
    "settlement_direct_allocations",
}
COMMENT_HEAD = "0015_sync_comments"

INITIAL_REVISION = "0009_matching_ledger_versions"
MODULES = ("source", "review", "task", "invoice", "matching", "sync", "writeback", "identity", "settlement")


def test_entity_comments_cover_all_columns():
    for module in MODULES:
        importlib.import_module(f"backend.modules.{module}.entity")
    # 这些表仅由迁移保留，应用层没有实体。
    assert set(schema_metadata.tables) == ALL_TABLES - {
        "sync_cursors",
        "sync_lemon_jobs",
        "settlement_direct_allocations",
    }
    for table in schema_metadata.tables.values():
        assert table.comment and re.search(r"[\u4e00-\u9fff]", table.comment), table.name
        for column in table.c:
            assert column.comment and re.search(r"[\u4e00-\u9fff]", column.comment), column


def test_offline_comments_only_change_metadata():
    output = StringIO()
    config = _config(SCHEMA_INI, "mysql+pymysql://unused@localhost/unused?charset=utf8mb4")
    config.output_buffer = output
    command.upgrade(config, f"{INITIAL_REVISION}:{COMMENT_HEAD}", sql=True)
    sql = output.getvalue()
    assert sql.count("ALTER TABLE") == 26
    assert sql.count("MODIFY COLUMN") == 422
    assert "AUTO_INCREMENT" in sql
    assert "DEFAULT CURRENT_TIMESTAMP(6)" in sql
    assert "GENERATED ALWAYS AS" in sql
    assert "STORED COMMENT" in sql
    assert "待复核" in sql
    assert not re.search(r"\b(DROP|TRUNCATE|DELETE|INSERT|CREATE TABLE)\b", sql)
    assert sql.count("UPDATE ") == 6  # 只推进六步 schema_version。
    assert sql.count("UPDATE schema_version ") == 6


def snapshot(engine):
    inspector = inspect(engine)
    structures, data, comments = {}, {}, {}
    with engine.connect() as connection:
        for name in sorted(TABLES | {"legacy_comment_sentinel"}):
            columns = inspector.get_columns(name)
            comments[name] = {c["name"]: c.pop("comment", None) for c in columns}
            structures[name] = {
                "columns": repr(columns),
                "pk": inspector.get_pk_constraint(name),
                "indexes": inspector.get_indexes(name),
                "foreign_keys": inspector.get_foreign_keys(name),
                "checks": inspector.get_check_constraints(name),
            }
            if engine.dialect.name == "mysql":
                comments[name]["__table__"] = inspector.get_table_comment(name)["text"]
            data[name] = connection.execute(text(f"SELECT * FROM `{name}` ORDER BY 1")).fetchall()
    return structures, data, comments


def seed(engine):
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE legacy_comment_sentinel (id INTEGER PRIMARY KEY)"))
        connection.execute(text("INSERT INTO legacy_comment_sentinel VALUES (71)"))
        order, line = purchase_line(connection)
        connection.execute(
            text(
                "UPDATE source_purchase_order_lines SET quantity=123456789.12345678, amount=123456789.123456"
            )
        )
        review = insert(
            connection,
            "review_records",
            ns_account="prod",
            customs_declaration_id=1,
            revision=1,
            content_sha256="a" * 64,
            approved_by="测试用户",
            approved_at=NOW,
        )
        task = insert(
            connection,
            "task_tasks",
            review_id=review,
            ns_account="prod",
            customs_declaration_id=1,
            group_key="b" * 64,
        )
        insert(
            connection,
            "task_lines",
            task_id=task,
            review_line_id=1,
            purchase_order_id=order,
            purchase_line_id=line,
            expected_quantity="123456789.12345678",
        )
        insert(
            connection,
            "matching_allocations",
            invoice_id=1,
            invoice_item_id=2,
            purchase_line_id=line,
            quantity="1.00000001",
            amount="1.000001",
            proposed_by="测试用户",
            proposed_at=NOW,
            request_id=str(uuid4()),
        )


def assert_mysql_comments(engine, comments):
    if engine.dialect.name != "mysql":
        return
    assert sum(len(comments[name]) - 1 for name in TABLES) == 422
    for name in TABLES:
        assert all(value and re.search(r"[\u4e00-\u9fff]", value) for value in comments[name].values()), name
    # 0015 的完整备注以冻结的六份 DDL 为准。后续新增、移除或改名的字段
    # 不能用当前实体反推，当前实体另由 test_entity_comments_cover_all_columns 校验。
    directory = Path(__file__).resolve().parents[1] / "migrations" / "comments_20261015"
    expected = {}
    for path in sorted(directory.glob("*_upgrade.sql")):
        for statement in path.read_text(encoding="utf-8").split(";\n"):
            if not statement.strip():
                continue
            table = re.search(r"ALTER TABLE `(\w+)`", statement)
            title = re.search(r"COMMENT = '([^']+)'", statement)
            assert table and title and table[1] not in expected, path
            columns = re.findall(r"MODIFY COLUMN `?(\w+)`? .*? COMMENT '([^']+)'", statement)
            assert len(dict(columns)) == len(columns) == statement.count("MODIFY COLUMN"), table[1]
            expected[table[1]] = {"__table__": title[1], **dict(columns)}
    assert set(expected) == TABLES
    for name in TABLES:
        assert comments[name] == expected[name], name


def test_comment_upgrade_and_downgrade_preserve_structure_and_data(schema_engine):
    seed(schema_engine)
    url = schema_engine.url.render_as_string(hide_password=False)
    before_structure, before_data, before_comments = snapshot(schema_engine)
    command.upgrade(_config(SCHEMA_INI, url), COMMENT_HEAD)
    after_structure, after_data, after_comments = snapshot(schema_engine)
    assert after_structure == before_structure
    assert after_data == before_data
    assert after_comments["legacy_comment_sentinel"] == before_comments["legacy_comment_sentinel"]
    assert_mysql_comments(schema_engine, after_comments)
    command.downgrade(_config(SCHEMA_INI, url), INITIAL_REVISION)
    assert snapshot(schema_engine) == (before_structure, before_data, before_comments)
    command.upgrade(_config(SCHEMA_INI, url), COMMENT_HEAD)
    assert snapshot(schema_engine) == (after_structure, after_data, after_comments)
