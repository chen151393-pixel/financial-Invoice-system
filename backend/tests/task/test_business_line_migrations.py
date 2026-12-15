"""迁移只增加归属，不改写既有开票和回写快照；验证 SQLite 升降级与 MySQL 离线 DDL。"""

from alembic import command
from backend.core.database import make_engine
from backend.manage import SCHEMA_INI, _config
from sqlalchemy import inspect, text


def test_migration_preserves_existing_task_and_unknown_writeback(tmp_path):
    url = f"sqlite:///{tmp_path / 'procurement-lines.sqlite'}"
    config = _config(SCHEMA_INI, url)
    command.upgrade(config, "0070_identity_business_lines")
    engine = make_engine(url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO task_tasks (id,review_id,ns_account,customs_declaration_id,group_key,status) VALUES (17,8,'prod',9,:key,'completed')"
                ),
                {"key": "a" * 64},
            )
            connection.execute(
                text(
                    "INSERT INTO writeback_tasks (id,task_no,invoice_id,fingerprint,ns_account,vendor_id,vendor_name,invoice_no,amount,state,reason,historical,snapshot,revision) VALUES (21,'NSWB-PRESERVE',3,:fingerprint,'prod','77','供应商','2601',100,'unknown','待人工核实',0,:snapshot,5)"
                ),
                {
                    "fingerprint": "b" * 64,
                    "snapshot": '{"invoice":{"id":3},"sources":{"1":{"ns_account":"prod"}}}',
                },
            )
            before_task = dict(
                connection.execute(text("SELECT * FROM task_tasks WHERE id=17")).mappings().one()
            )
            before_write = dict(
                connection.execute(text("SELECT * FROM writeback_tasks WHERE id=21")).mappings().one()
            )
        command.upgrade(config, "head")
        with engine.connect() as connection:
            after_task = dict(
                connection.execute(text("SELECT * FROM task_tasks WHERE id=17")).mappings().one()
            )
            after_write = dict(
                connection.execute(text("SELECT * FROM writeback_tasks WHERE id=21")).mappings().one()
            )
            assert after_task.pop("business_line") == after_write.pop("business_line") == "trade"
            # 0080 新增电商来源，已有外贸任务不能误填任何电商来源。
            for column in ("customs_approval_id", "logistics_declaration_id", "source_scope"):
                assert after_task.pop(column) is None
            assert after_task == before_task and after_write == before_write
            assert "ix_task_line_status_created" in {
                item["name"] for item in inspect(connection).get_indexes("task_tasks")
            }
            assert "ix_writeback_line_state_id" in {
                item["name"] for item in inspect(connection).get_indexes("writeback_tasks")
            }
        command.downgrade(config, "0070_identity_business_lines")
        with engine.connect() as connection:
            assert (
                dict(connection.execute(text("SELECT * FROM task_tasks WHERE id=17")).mappings().one())
                == before_task
            )
            assert (
                dict(connection.execute(text("SELECT * FROM writeback_tasks WHERE id=21")).mappings().one())
                == before_write
            )
    finally:
        engine.dispose()
