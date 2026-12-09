"""抬头备注只解释已有归属，不补造历史抬头或改变业务结构。"""

import importlib
import re
from io import StringIO

from alembic import command
from backend.manage import SCHEMA_INI, _config
from backend.modules.review.entity.customs_import_job import customs_import_jobs
from backend.modules.review.entity.customs_receipt import customs_receipts

MIGRATION = importlib.import_module("backend.migrations.versions.0064_review_title_comments")


def test_title_comments_match_current_entities():
    tables = {table.name: table for table in (customs_import_jobs, customs_receipts)}
    for table, columns in MIGRATION.COLUMNS.items():
        for name, length, _, description in columns:
            column = tables[table].c[name]
            assert column.comment == description
            assert column.nullable and column.type.length == length


def test_offline_title_comments_only_change_four_comments():
    output = StringIO()
    config = _config(SCHEMA_INI, "mysql+pymysql://unused@localhost/unused?charset=utf8mb4")
    config.output_buffer = output
    command.upgrade(config, "0063_settlement_field_comments:0064_review_title_comments", sql=True)
    sql = output.getvalue()
    assert len(re.findall(r"\bMODIFY\b", sql)) == 4
    assert sql.count("UPDATE schema_version ") == 1
    assert sql.count(" NULL COMMENT ") == 4
    assert not re.search(r"\b(DROP|TRUNCATE|DELETE|INSERT|CREATE|ADD|RENAME)\b", sql)
    assert not re.search(r"UPDATE (?!schema_version\b)", sql)
