"""从旧库真实升级：只加代际标记和停用旧执行，保留旧游标、分页及来源原文。"""

from datetime import datetime

import pytest
from alembic import command
from backend.core.database import make_engine
from backend.manage import SCHEMA_INI, _config, upgrade_schema
from backend.modules.source.entity.logistics_declaration import logistics_declarations, logistics_versions
from backend.modules.sync.entity.logistics_job import logistics_jobs, logistics_pages
from backend.modules.sync.entity.logistics_plan import logistics_plans
from sqlalchemy import insert, select


def test_legacy_protocol_upgrade_retains_evidence_and_stops_old_work(tmp_path):
    url = f"sqlite:///{tmp_path / 'legacy-protocol.sqlite'}"
    command.upgrade(_config(SCHEMA_INI, url), "0066_source_supplier_lines")
    engine = make_engine(url)
    snapshot = {
        "declarationId": "old-stable-id",
        "returnVersionId": "old-version",
        "importedAt": "2026-12-01T01:00:00Z",
        "rows": [{"quantity": "3.00", "totalAmount": "4.01"}],
    }
    try:
        with engine.begin() as c:
            job_id = c.execute(
                insert(logistics_jobs).values(
                    scope_key="scope",
                    request_id="old-request",
                    owner="admin",
                    container_no="CN-001",
                    page_limit=20,
                    trigger_type="schedule",
                    phase="running",
                    cursor="old-opaque-cursor",
                    page_count=1,
                    read_count=1,
                )
            ).inserted_primary_key[0]
            c.execute(
                insert(logistics_pages).values(
                    job_id=job_id, page_no=0, cursor_sha256="a" * 64, payload={"data": [snapshot]}
                )
            )
            c.execute(
                insert(logistics_plans).values(
                    scope_key="scope",
                    owner="admin",
                    revision=3,
                    enabled=True,
                    times=["02:00"],
                    next_run_at=datetime(2026, 12, 10),
                )
            )
            head_id = c.execute(
                insert(logistics_declarations).values(
                    scope_key="scope",
                    external_id="old-stable-id",
                    version_id="old-version",
                    content_sha256="b" * 64,
                    container_no="CN-001",
                    declaration_no="001234567890123456",
                    customs_title="旧采购抬头",
                    is_active=True,
                    review_required=False,
                    last_job_id=job_id,
                    revision=1,
                    snapshot=snapshot,
                )
            ).inserted_primary_key[0]
            c.execute(
                insert(logistics_versions).values(
                    declaration_id=head_id,
                    revision=1,
                    version_id="old-version",
                    is_active=True,
                    snapshot=snapshot,
                    job_id=job_id,
                )
            )
        upgrade_schema(url)
        with engine.connect() as c:
            job = c.execute(select(logistics_jobs)).mappings().one()
            plan = c.execute(select(logistics_plans)).mappings().one()
            head = c.execute(select(logistics_declarations)).mappings().one()
            version = c.execute(select(logistics_versions)).mappings().one()
            assert (
                job["protocol"] == plan["protocol"] == head["protocol"] == version["protocol"] == "returns-v1"
            )
            assert (
                job["phase"] == "failed" and job["cursor"] == "old-opaque-cursor" and job["page_count"] == 1
            )
            assert job["start_date"] is None and job["end_date"] is None
            assert c.execute(select(logistics_pages.c.payload)).scalar_one() == {"data": [snapshot]}
            assert not plan["enabled"] and plan["next_run_at"] is None and plan["revision"] == 4
            assert plan["lookback_days"] is None
            assert head["external_id"] == "old-stable-id" and head["is_active"] and head["review_required"]
            assert head["snapshot"] == version["snapshot"] == snapshot
        with pytest.raises(RuntimeError, match="已有物流来源证据"):
            command.downgrade(_config(SCHEMA_INI, url), "0066_source_supplier_lines")
    finally:
        engine.dispose()
