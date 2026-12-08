"""在独立 MySQL 随机测试库验证合同修复互斥与事务回滚，不连接线上。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from backend.core.errors import ApiError
from backend.modules.task.dao import event_dao
from backend.tests.test_matching_mysql import engine as engine
from backend.tests.test_source_storage import ns as ns
from backend.tests.test_source_storage import rows
from backend.tests.test_task import USER
from backend.tests.test_task import app_services as app_services
from backend.tests.test_task import approved as approved
from backend.tests.test_task_contract_recovery import recovery as recovery
from backend.tests.test_task_contract_recovery import target


def test_recovery_web_and_second_recovery_share_mysql_lock(
    engine, app_services, approved, recovery, tmp_path, monkeypatch
):
    row = recovery.inspect(target(app_services, approved["id"]))
    entered, finish = Event(), Event()
    original = recovery.contracts.download

    def download(*args):
        entered.set()
        assert finish.wait(20)
        return original(*args)

    monkeypatch.setattr(recovery.contracts, "download", download)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(recovery.recover, row, tmp_path, "run-test", "测试操作员")
        try:
            assert entered.wait(20)
            with pytest.raises(ApiError, match="正在下载"):
                app_services["documents"].prepare(row["taskId"], row["orderId"], USER)
            with pytest.raises(ApiError, match="正在下载"):
                recovery.recover(row, tmp_path, "run-test", "测试操作员")
        finally:
            finish.set()
        assert future.result(timeout=20)["status"] == "repaired"
    assert len(recovery.contracts.calls) == 1
    assert len(rows(engine, "SELECT * FROM task_documents")) == 1


def test_mysql_audit_failure_rolls_back_and_cached_original_resumes(
    engine, app_services, approved, recovery, tmp_path, monkeypatch
):
    row = recovery.inspect(target(app_services, approved["id"]))
    with monkeypatch.context() as patch:

        def fail(*args):
            raise RuntimeError("模拟审计写入故障")

        patch.setattr(event_dao, "append", fail)
        with pytest.raises(RuntimeError, match="审计写入"):
            recovery.recover(row, tmp_path, "run-test", "测试操作员")
    assert rows(engine, "SELECT * FROM task_documents") == []
    assert rows(engine, "SELECT status FROM task_contract_jobs")[0]["status"] == "pending"
    assert rows(engine, "SELECT status FROM task_tasks")[0]["status"] == "documents_pending"
    assert list(recovery.archive.root.rglob("*.pdf"))
    recovery.contracts.content = b"%PDF-1.4 regenerated after crash"
    assert recovery.recover(row, tmp_path, "run-test", "测试操作员")["status"] == "repaired"
    assert len(recovery.contracts.calls) == 1
