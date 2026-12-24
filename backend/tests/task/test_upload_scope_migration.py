"""已在传输中的旧批次升级后不改变清单和范围，有范围的批次禁止丢失边界。"""

from uuid import uuid4

import pytest
from alembic import command
from backend.manage import SCHEMA_INI, _config
from backend.tests.test_schema_baseline import NOW, insert
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import text

INITIAL_REVISION = "0096_task_signed_revoke"


def test_scope_upgrade_keeps_existing_uploads(schema_engine):
    config = _config(SCHEMA_INI, schema_engine.url.render_as_string(hide_password=False))
    with schema_engine.begin() as db:
        insert(
            db,
            "task_signed_upload_jobs",
            id=str(uuid4()),
            batch_id=str(uuid4()),
            business_line="trade",
            actor="user:admin",
            position=0,
            manifest_sha256="a" * 64,
            filename="a.pdf",
            order_no="",
            size_bytes=9,
            received_bytes=4,
            status="uploading",
            reason="",
            created_at=NOW,
            updated_at=NOW,
        )
    command.upgrade(config, "0097_task_upload_scope")
    with schema_engine.begin() as db:
        assert db.execute(
            text("SELECT task_scope, received_bytes, manifest_sha256 FROM task_signed_upload_jobs")
        ).one() == (None, 4, "a" * 64)
        db.execute(text("UPDATE task_signed_upload_jobs SET task_scope=:scope"), {"scope": '{"taskId":"1"}'})
    with pytest.raises(RuntimeError, match="不能降级"):
        command.downgrade(config, INITIAL_REVISION)
