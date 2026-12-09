"""本地账套目录：真实迁移、幂等、作用域隔离及离线抬头查询。"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from alembic import command
from backend.manage import SCHEMA_INI, _config
from backend.modules.sync.dto.lemon_account_dto import LemonAccountImport
from backend.modules.sync.service.lemon_account_catalog_service import LemonAccountCatalogService
from backend.modules.sync.service.lemon_account_service import LemonAccountService
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from pydantic import ValidationError
from sqlalchemy import text


def payload(name="上海绎色数码科技有限公司"):
    return LemonAccountImport(
        accounts=[
            {"asid": "103793251", "name": name, "edition": "free"},
            {"asid": "200472668", "name": "上海毅鑫实业有限公司", "edition": "professional"},
        ]
    )


def test_import_is_idempotent_updates_name_and_isolates_scope(schema_engine):
    service = LemonAccountCatalogService(schema_engine, "scope-a")
    assert service.import_accounts(payload(), "local:manual") == {"created": 2, "updated": 0, "unchanged": 0}
    assert service.import_accounts(payload(), "local:manual") == {"created": 0, "updated": 0, "unchanged": 2}
    assert service.import_accounts(payload("已确认的新名称"), "local:manual") == {
        "created": 0,
        "updated": 1,
        "unchanged": 1,
    }
    assert service.titles()[0] == {"id": "103793251", "name": "已确认的新名称"}
    assert LemonAccountCatalogService(schema_engine, "scope-b").titles() == []
    with schema_engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM sync_lemon_bindings")).scalar() == 0


def test_local_titles_do_not_call_upstream_or_require_bound_account(schema_engine):
    binding = SimpleNamespace(engine=schema_engine, system_scope=lambda: "scope-a", settings=None)
    client = Mock()
    LemonAccountCatalogService(schema_engine, "scope-a").import_accounts(payload(), "local:manual")
    accounts = LemonAccountService(binding, client)
    assert len(accounts.receipt_titles()) == 2
    assert client.mock_calls == []


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [{"asid": "bad", "name": "测试", "edition": "free"}],
        [{"asid": "1", "name": "  ", "edition": "free"}],
        [{"asid": "1", "name": "测试", "edition": "unknown"}],
        [{"asid": "1", "name": "测试", "edition": "free"}] * 2,
    ],
)
def test_invalid_import_is_rejected(rows):
    with pytest.raises(ValidationError):
        LemonAccountImport(accounts=rows)


def test_migration_refuses_to_delete_imported_titles(schema_engine):
    service = LemonAccountCatalogService(schema_engine, "scope-a")
    service.import_accounts(payload(), "local:manual")
    config = _config(SCHEMA_INI, schema_engine.url.render_as_string(hide_password=False))
    with pytest.raises(RuntimeError, match="不能自动删除抬头"):
        command.downgrade(config, "0059_review_customs_titles")
    assert len(service.titles()) == 2
