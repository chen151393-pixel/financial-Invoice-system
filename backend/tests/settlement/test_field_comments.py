"""结汇备注迁移：保留实际结构、历史流水和不受实体管理的旧表。"""

import importlib
import re
from io import StringIO

import pytest
from alembic import command
from backend.core.schema import schema_metadata
from backend.manage import SCHEMA_INI, _config
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import inspect, text
from sqlalchemy.dialects import mysql

INITIAL_REVISION = "0062_source_logistics"
REVISION = "0063_settlement_field_comments"
MIGRATION = importlib.import_module(f"backend.migrations.versions.{REVISION}")
TABLES = (*MIGRATION.COLUMNS, "ns_previews")


def _type_signature(type_, dialect):
    value = str(type_.compile(dialect=dialect))
    charset = re.search(r"CHARACTER SET (\w+)", value)
    collation = re.search(r"COLLATE (\w+)", value)
    # MySQL 重述列备注后可能显式写出由 COLLATE 唯一决定的同一字符集；保留排序规则和精度。
    if charset and collation and collation[1].startswith(charset[1] + "_"):
        value = re.sub(r" CHARACTER SET \w+", "", value)
    return value


def _snapshot(engine):
    inspector = inspect(engine)
    structures, rows, comments = {}, {}, {}
    with engine.connect() as connection:
        for table in TABLES:
            columns = inspector.get_columns(table)
            comments[table] = {c["name"]: c.pop("comment", None) for c in columns}
            for column in columns:
                column["type"] = _type_signature(column["type"], engine.dialect)
            structures[table] = {
                "columns": repr(columns),
                "primary": inspector.get_pk_constraint(table),
                "indexes": inspector.get_indexes(table),
                "foreign_keys": inspector.get_foreign_keys(table),
                "checks": inspector.get_check_constraints(table),
            }
            if engine.dialect.name == "mysql":
                comments[table]["__table__"] = inspector.get_table_comment(table)["text"]
            rows[table] = connection.execute(text(f"SELECT * FROM `{table}` ORDER BY 1")).fetchall()
    return structures, rows, comments


def test_comment_snapshot_preserves_meaningful_type_differences():
    dialect = mysql.dialect()
    implicit = mysql.VARCHAR(200, collation="utf8mb4_bin")
    explicit = mysql.VARCHAR(200, charset="utf8mb4", collation="utf8mb4_bin")
    different = mysql.VARCHAR(200, charset="utf8mb4", collation="utf8mb4_unicode_ci")
    assert _type_signature(implicit, dialect) == _type_signature(explicit, dialect)
    assert _type_signature(implicit, dialect) != _type_signature(different, dialect)
    assert _type_signature(mysql.DECIMAL(24, 6), dialect) != _type_signature(mysql.DECIMAL(26, 8), dialect)


def test_offline_field_comments_never_change_data_or_constraints():
    output = StringIO()
    config = _config(SCHEMA_INI, "mysql+pymysql://unused@localhost/unused?charset=utf8mb4")
    config.output_buffer = output
    command.upgrade(config, f"{INITIAL_REVISION}:{REVISION}", sql=True)
    sql = output.getvalue()
    assert len(re.findall(r"\b(?:MODIFY|CHANGE)\b", sql)) == 15
    assert sql.count("UPDATE schema_version ") == 1
    assert "NUMERIC(24, 6) NOT NULL COMMENT" in sql
    assert "BIGINT UNSIGNED NULL COMMENT" in sql
    assert "DEFAULT CURRENT_TIMESTAMP(6)" in sql
    assert not re.search(r"\b(DROP|TRUNCATE|DELETE|INSERT|CREATE|ADD|RENAME)\b", sql)
    assert not re.search(r"UPDATE (?!schema_version\b)", sql)


def test_migration_comments_match_runtime_entities():
    importlib.import_module("backend.modules.settlement.entity")
    for table, columns in MIGRATION.COLUMNS.items():
        for name, _, _, _, description in columns:
            assert schema_metadata.tables[table].c[name].comment == description
    assert schema_metadata.tables[MIGRATION.RECEIPTS].comment == MIGRATION.AFTER_TABLE


@pytest.mark.parametrize("with_drift", [False, True])
def test_field_comments_preserve_history_structure_and_defaults(schema_engine, with_drift):
    engine = schema_engine
    if with_drift and engine.dialect.name != "mysql":
        pytest.skip("实际类型、排序规则及默认值漂移的保留只在 MySQL 验证")
    with engine.begin() as connection:
        if with_drift:
            # 备注修复不是类型修复；目标库即使与离线声明不同，也应原样保留并另行审查。
            connection.execute(
                text("ALTER TABLE settlement_bank_receipts MODIFY amount DECIMAL(26,8) NOT NULL")
            )
            connection.execute(
                text("""ALTER TABLE settlement_bank_receipts MODIFY receiving_account
                VARCHAR(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                NULL DEFAULT '未登记' COMMENT '现场备注'""")
            )
        # 模拟迁移链外保留的历史表，包括结果未知的记录；备注迁移不能触碰它。
        connection.execute(text("CREATE TABLE ns_previews (id INTEGER PRIMARY KEY, state VARCHAR(20))"))
        connection.execute(text("INSERT INTO ns_previews VALUES (19, 'unknown')"))
        connection.execute(
            text("""INSERT INTO settlement_bank_receipts
            (receipt_date, receipt_time, receiving_company, receiving_account, payer_name, payer_key,
             customer_name, customer_key, currency, amount, reference, source_file, source_row,
             import_key, imported_by, imported_at)
            VALUES ('2026-12-01', NULL, '收款主体', NULL, '代付人', 'PAYER', '客户', 'CUSTOMER',
                    'EUR', 123456789.123456, NULL, '历史.xlsx', 3, NULL, 'test', '2026-12-01 00:00:00')""")
        )
    config = _config(SCHEMA_INI, engine.url.render_as_string(hide_password=False))
    before_structure, before_rows, before_comments = _snapshot(engine)
    command.upgrade(config, REVISION)
    structure, rows, comments = _snapshot(engine)
    assert structure == before_structure
    assert rows == before_rows
    assert comments["ns_previews"] == before_comments["ns_previews"]
    if engine.dialect.name == "mysql":
        for table, columns in MIGRATION.COLUMNS.items():
            for name, _, _, _, description in columns:
                assert comments[table][name] == description
        assert comments[MIGRATION.RECEIPTS]["__table__"] == MIGRATION.AFTER_TABLE
    # 降级只恢复旧的声明备注，重新升级仍能收敛；不要求恢复人为改过的线上文字。
    command.downgrade(config, INITIAL_REVISION)
    assert _snapshot(engine)[:2] == (before_structure, before_rows)
    command.upgrade(config, REVISION)
    assert _snapshot(engine) == (structure, rows, comments)
