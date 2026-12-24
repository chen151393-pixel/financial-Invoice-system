"""旧回签登记升级后仍有效，撤销后可多次上传，禁止降级复活旧版本。"""

import pytest
from alembic import command
from backend.manage import SCHEMA_INI, _config
from backend.tests.test_schema_baseline import insert
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

INITIAL_REVISION = "0095_source_logistics_basis"


def test_revoke_upgrade_keeps_old_record(schema_engine):
    engine = schema_engine
    config = _config(SCHEMA_INI, engine.url.render_as_string(hide_password=False))
    data = dict(
        purchase_order_id=12,
        customs_declaration_id=5,
        order_no="SUB-12",
        original_filename="test.pdf",
        filename="test.pdf",
        sha256="a" * 64,
        archive_path="/share/test.pdf",
        uploaded_by="user:admin",
    )
    with engine.begin() as db:
        original = insert(db, "task_signed_contracts", **data)
    command.upgrade(config, "0096_task_signed_revoke")
    with engine.connect() as db:
        assert db.execute(text("SELECT id, active FROM task_signed_contracts")).one() == (original, 1)
    with pytest.raises(IntegrityError), engine.begin() as db:
        insert(db, "task_signed_contracts", **data)
    with engine.begin() as db:
        for _ in range(2):
            assert (
                db.execute(text("UPDATE task_signed_contracts SET active=NULL WHERE active=1")).rowcount == 1
            )
            insert(db, "task_signed_contracts", **data)
    with pytest.raises(RuntimeError, match="撤销"):
        command.downgrade(config, INITIAL_REVISION)
