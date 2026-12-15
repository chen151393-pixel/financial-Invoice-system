"""重复确认只能产生一次本地删除和一次审计，需专用 MySQL 测试库。"""

from backend.core.config import load_settings
from backend.modules.identity.entity import audit
from backend.modules.identity.service.access_service import AccessService
from backend.modules.identity.service.directory_preview_service import DirectoryPreviewService
from backend.modules.identity.service.session_service import IdentityService
from backend.tests.identity.test_feishu_login import FakeFeishu
from backend.tests.test_matching_mysql import engine as engine
from backend.tests.test_matching_mysql import race
from sqlalchemy import select


def test_concurrent_duplicate_deletion_records_once(engine, env):
    actor = "user:admin"
    identity, feishu = IdentityService(load_settings(env)), FakeFeishu()
    directory = DirectoryPreviewService(engine, identity, feishu)
    for ids in (["u-zhang"], []):
        directory.apply(directory.create(actor)["id"], {"departmentIds": [], "userIds": ids}, actor)
    service = AccessService(engine, identity, feishu)
    member = service.overview(actor).users[0]
    assert member.deletion.allowed

    def remove():
        service.delete_user(member.id, member.deletion.requestId, actor)

    assert race(remove, remove) == ["ok", "ok"]
    assert member.id not in {user.id for user in service.overview(actor).users}
    with engine.connect() as connection:
        record = connection.execute(select(audit).where(audit.c.action == "user_delete")).one()
        assert record.target == str(member.id)
