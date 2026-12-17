"""财务异常聚合回填与混合版本的兼容口径。"""

import json
from datetime import datetime

from alembic import command
from backend.manage import SCHEMA_INI, _config
from backend.modules.review.dao.declaration_snapshot_dao import browse
from backend.modules.review.dto.review_dto import DeclarationListQuery
from backend.tests.test_navigation_query_performance import measured
from backend.tests.test_schema_baseline import insert
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import text

INITIAL_REVISION = "0093_source_empty_columns"
TARGET = "0094_review_margin_flags"
NOW = "2026-12-16 00:00:00"


def test_backfilled_flags_use_no_json_and_legacy_inserts_match(schema_engine):
    engine = schema_engine
    config = _config(SCHEMA_INI, engine.url.render_as_string(hide_password=False))
    with engine.begin() as db:
        insert(
            db,
            "review_calculation_jobs",
            ns_account="fixture",
            requested_revision=1,
            completed_revision=1,
            calculation_key="test",
        )
        for identity, statuses in ((1, ["negative", "unit_mismatch"]), (2, ["unit_mismatch"]), (3, [])):
            insert(
                db,
                "review_declaration_snapshots",
                customs_declaration_id=identity,
                ns_account="fixture",
                review_status="pending",
                source_changed=False,
                margin_alert=True,
                auto_eligible=False,
                search_text="",
                payload=json.dumps(
                    {"id": identity, "customsLines": [{"marginStatus": status} for status in statuses]}
                ),
                calculated_at=NOW,
            )
    command.upgrade(config, TARGET)

    def read(db, status="unit_mismatch"):
        return browse(
            db,
            DeclarationListQuery(status=status, pageSize=1),
            "test",
            datetime(2026, 12, 1),
            datetime(2027, 1, 1),
        )

    with engine.begin() as db:
        flags = db.execute(
            text(
                "SELECT customs_declaration_id, margin_negative, unit_mismatch "
                "FROM review_declaration_snapshots ORDER BY customs_declaration_id"
            )
        ).all()
        assert flags == [(1, 1, 1), (2, 0, 1), (3, 0, 0)]
        before, statements = measured(engine, lambda: read(db))
        assert before[0]["marginAlert"] == 1 and before[0]["unitMismatch"] == before[1] == 2
        assert json.loads(before[2][0]["payload"])["id"] == 2
        assert not any("json_contains" in sql.lower() or "json_each" in sql.lower() for sql in statements)
        # 半回填仍独立统计，避免已写入的标记在兼容查询中再次计数。
        db.execute(
            text("UPDATE review_declaration_snapshots SET unit_mismatch=NULL WHERE customs_declaration_id=1")
        )
        legacy, statements = measured(engine, lambda: read(db))
        assert legacy == before
        assert any("json_contains" in sql.lower() or "json_each" in sql.lower() for sql in statements)
