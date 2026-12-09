"""0069 升级到 0070 保留旧资料，只迁移明确的单岗位业务。"""

from alembic import command
from backend.core.database import make_engine
from backend.manage import SCHEMA_INI, _config
from sqlalchemy import text


def test_migrate_single_duty_and_preserve_conflicting_legacy_data(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'business-lines.sqlite'}")
    config = _config(SCHEMA_INI, str(engine.url))
    command.upgrade(config, "0069_identity_business_assignments")
    with engine.begin() as connection:
        for index, purchase, finance in (
            (1, '["trade"]', "[]"),
            (2, "[]", '["ecommerce"]'),
            (3, '["trade"]', '["ecommerce"]'),
            (4, "[]", "[]"),
        ):
            connection.execute(
                text("""INSERT INTO identity_users
                (user_id,name,active,purchase_business_lines,finance_business_lines,synced_at)
                VALUES (:id,'合成人员',1,:purchase,:finance,CURRENT_TIMESTAMP)"""),
                {"id": str(index), "purchase": purchase, "finance": finance},
            )
    command.upgrade(config, "0070_identity_business_lines")
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT business_lines,purchase_business_lines,finance_business_lines FROM identity_users ORDER BY id"
            )
        ).all()
        import json

        assert [json.loads(row.business_lines) for row in rows] == [["trade"], ["ecommerce"], [], []]
        assert json.loads(rows[2].purchase_business_lines) == ["trade"]
        assert json.loads(rows[2].finance_business_lines) == ["ecommerce"]
    engine.dispose()
