"""合同定向修复：隔离来源/审核/任务链与真实临时文件，不访问线上 NS 或共享盘。"""

import hashlib
import json
from pathlib import Path

import pytest
from backend.core.errors import ApiError
from backend.modules.task.repair_contracts_20261126 import TARGETS, apply, preview
from backend.modules.task.service.contract_recovery_service import ContractRecoveryService
from backend.tests.test_source_storage import bundle, customs, purchase, rows, save
from backend.tests.test_task import (
    USER,
    approve,
)
from backend.tests.test_task import (
    app_services as app_services,
)
from backend.tests.test_task import (
    approved as approved,
)
from backend.tests.test_task import (
    engine as engine,
)
from backend.tests.test_task import (
    ns as ns,
)


@pytest.fixture
def recovery(app_services, approved):
    documents = app_services["documents"]
    return ContractRecoveryService(
        documents.engine, documents.directory, documents.contracts, documents.archive
    )


def target(app_services, task_id):
    detail = app_services["tasks"].detail(task_id)
    return {
        "recordNo": detail.task.recordNumber,
        "supplier": detail.task.supplier,
        "company": detail.task.company,
        "orderNo": detail.documents[0].orderNumber,
    }


def fail_archive(app_services, task_id, monkeypatch):
    documents = app_services["documents"]
    order_id = int(app_services["tasks"].detail(task_id).documents[0].orderId)
    with monkeypatch.context() as patch:

        def fail(*args):
            raise ApiError(503, "共享盘保存失败")

        patch.setattr(documents.archive, "save", fail)
        with pytest.raises(ApiError):
            documents.prepare(task_id, order_id, USER)
    return order_id


def test_manifest_has_exactly_16_contracts_and_11_tasks():
    assert len(TARGETS) == len({(row["recordNo"], row["orderNo"]) for row in TARGETS}) == 16
    assert len({(row["recordNo"], row["supplier"]) for row in TARGETS}) == 11


def test_preview_only_reads_no_download_or_database_change(recovery, app_services, approved, engine):
    before = rows(engine, "SELECT * FROM task_tasks")
    row = recovery.inspect(target(app_services, approved["id"]))
    assert row["action"] == "repair"
    assert not app_services["contracts"].calls
    assert rows(engine, "SELECT * FROM task_tasks") == before
    assert rows(engine, "SELECT * FROM task_documents") == []


def test_failed_first_digest_can_be_rebased_with_audit(
    recovery, app_services, approved, engine, tmp_path, monkeypatch
):
    task_id = approved["id"]
    fail_archive(app_services, task_id, monkeypatch)
    before = rows(engine, "SELECT * FROM task_documents")[0]
    reviews = rows(engine, "SELECT * FROM review_records")
    lines = rows(engine, "SELECT * FROM task_lines")
    app_services["contracts"].content = b"%PDF-1.4 new current contract"
    row = recovery.inspect(target(app_services, task_id))
    result = recovery.recover(row, tmp_path, "run-test", "测试操作员")
    assert result["status"] == "repaired"
    document = rows(engine, "SELECT * FROM task_documents")[0]
    assert document["id"] == before["id"]
    assert document["status"] == "archived" and document["error_message"] is None
    assert document["sha256"] == hashlib.sha256(app_services["contracts"].content).hexdigest()
    assert rows(engine, "SELECT * FROM review_records") == reviews
    assert rows(engine, "SELECT * FROM task_lines") == lines
    tasks = rows(engine, "SELECT * FROM task_tasks")
    assert len(tasks) == 1 and tasks[0]["id"] == task_id and tasks[0]["status"] == "notify_pending"
    audit = rows(engine, "SELECT * FROM task_events WHERE event_type='contract_recovered'")[0]
    assert json.loads(audit["details"])["before"]["document"]["sha256"] == before["sha256"]
    assert rows(engine, "SELECT * FROM task_notifications") == []
    assert rows(engine, "SELECT * FROM task_contract_jobs")[0]["status"] == "completed"


def test_archived_missing_file_restored_and_repeat_skips(recovery, app_services, approved, engine, tmp_path):
    task_id = approved["id"]
    order_id = int(app_services["tasks"].detail(task_id).documents[0].orderId)
    app_services["documents"].prepare(task_id, order_id, USER)
    before = rows(engine, "SELECT * FROM task_documents")[0]
    Path(before["archive_path"]).unlink()
    app_services["contracts"].content = b"%PDF-1.4 restored current original"
    row = recovery.inspect(target(app_services, task_id))
    assert row["action"] == "repair"
    recovery.recover(row, tmp_path, "run-test", "测试操作员")
    calls = len(app_services["contracts"].calls)
    assert recovery.recover(row, tmp_path, "run-test", "测试操作员")["status"] == "skipped"
    assert len(app_services["contracts"].calls) == calls
    assert rows(engine, "SELECT status FROM task_tasks")[0]["status"] == "notify_pending"
    assert Path(before["archive_path"]).read_bytes() == app_services["contracts"].content
    assert len(rows(engine, "SELECT * FROM task_events WHERE event_type='contract_recovered'")) == 1


def test_conflicting_existing_pdf_never_overwritten(recovery, app_services, approved, engine, tmp_path):
    row = recovery.inspect(target(app_services, approved["id"]))
    original_save = recovery.archive.save

    def conflict(declaration, order, supplier, content, extension=".pdf"):
        original_save(declaration, order, supplier, b"%PDF-1.4 existing different original", extension)
        return original_save(declaration, order, supplier, content, extension)

    recovery.archive.save = conflict
    with pytest.raises(ApiError, match="同名但内容不同"):
        recovery.recover(row, tmp_path, "run-test", "测试操作员")
    assert rows(engine, "SELECT * FROM task_documents") == []
    assert rows(engine, "SELECT status FROM task_tasks")[0]["status"] == "documents_pending"
    assert next(recovery.archive.root.rglob("*.pdf")).read_bytes() == b"%PDF-1.4 existing different original"


@pytest.mark.parametrize("extension", [".pdf", ".xlsx"])
def test_commit_failure_reuses_cached_contract_without_redownload(
    recovery, app_services, approved, engine, tmp_path, monkeypatch, extension
):
    if extension == ".xlsx":
        contract = Path(__file__).parents[1] / "modules/source/templates/subpo_contract.xlsx"
        app_services["contracts"].content = contract.read_bytes()
        original = app_services["contracts"].download
        monkeypatch.setattr(
            app_services["contracts"], "download", lambda *args: {**original(*args), "extension": extension}
        )
    row = recovery.inspect(target(app_services, approved["id"]))
    with monkeypatch.context() as patch:

        def fail(*args):
            raise ApiError(503, "模拟写入失败")

        patch.setattr(recovery, "_commit", fail)
        with pytest.raises(ApiError, match="模拟写入失败"):
            recovery.recover(row, tmp_path, "run-test", "测试操作员")
    if extension == ".pdf":
        candidate = next(tmp_path.glob("candidate-*.json"))
        saved = json.loads(candidate.read_text(encoding="utf-8"))
        saved.pop("extension")
        candidate.write_text(json.dumps(saved), encoding="utf-8")
    app_services["contracts"].content = b"%PDF-1.4 later regenerated bytes"
    recovery.recover(row, tmp_path, "run-test", "测试操作员")
    assert len(app_services["contracts"].calls) == 1
    archived = next(recovery.archive.root.rglob("*" + extension))
    assert archived.read_bytes() != app_services["contracts"].content
    document = rows(engine, "SELECT * FROM task_documents")[0]
    assert document["filename"].endswith(extension)
    assert hashlib.sha256(archived.read_bytes()).hexdigest() == document["sha256"]
    assert rows(engine, "SELECT status FROM task_documents")[0]["status"] == "archived"


@pytest.mark.parametrize("extension", [".xlsx", ".xls", ".exe"])
def test_mismatched_or_unsupported_format_preserves_original_records(
    recovery, app_services, approved, engine, tmp_path, monkeypatch, extension
):
    original = app_services["contracts"].download
    monkeypatch.setattr(
        app_services["contracts"], "download", lambda *args: {**original(*args), "extension": extension}
    )
    row = recovery.inspect(target(app_services, approved["id"]))
    before = rows(engine, "SELECT * FROM task_tasks")
    with pytest.raises(ApiError, match="缓存校验失败"):
        recovery.recover(row, tmp_path, "run-test", "测试操作员")
    assert rows(engine, "SELECT * FROM task_tasks") == before
    assert rows(engine, "SELECT * FROM task_documents") == []
    assert rows(engine, "SELECT * FROM task_events WHERE event_type='contract_recovered'") == []
    assert not list(recovery.archive.root.rglob("*.xlsx"))


def test_shared_disk_failure_preserves_failed_document(
    recovery, app_services, approved, engine, tmp_path, monkeypatch
):
    fail_archive(app_services, approved["id"], monkeypatch)
    before = rows(engine, "SELECT * FROM task_documents")
    row = recovery.inspect(target(app_services, approved["id"]))
    app_services["contracts"].content = b"%PDF-1.4 new bytes"

    def fail(*args):
        raise ApiError(503, "共享盘仍未恢复")

    monkeypatch.setattr(recovery.archive, "save", fail)
    with pytest.raises(ApiError, match="共享盘仍未恢复"):
        recovery.recover(row, tmp_path, "run-test", "测试操作员")
    assert rows(engine, "SELECT * FROM task_documents") == before
    assert rows(engine, "SELECT * FROM task_events WHERE event_type='contract_recovered'") == []


def test_wrong_target_and_stale_snapshot_block_without_download(
    recovery, app_services, approved, engine, tmp_path, monkeypatch
):
    intended = target(app_services, approved["id"])
    with pytest.raises(ApiError, match="未找到唯一"):
        recovery.inspect({**intended, "supplier": "其他供应商"})
    row = recovery.inspect(intended)
    fail_archive(app_services, approved["id"], monkeypatch)
    app_services["contracts"].calls.clear()
    with pytest.raises(ApiError, match="自预览后已变化"):
        recovery.recover(row, tmp_path, "run-test", "测试操作员")
    assert not app_services["contracts"].calls


def test_two_orders_advance_only_after_both_files(recovery, app_services, engine, ns, tmp_path):
    save(ns, engine, bundle([purchase("300", "880"), purchase("301", "880")], [customs("880")]))
    approve(app_services, "CD880")
    task_id = next(
        row["id"] for row in rows(engine, "SELECT * FROM task_tasks") if row["record_no"] == "CD880"
    )
    first = target(app_services, task_id)
    detail = app_services["tasks"].detail(task_id)
    batch = [recovery.inspect({**first, "orderNo": doc.orderNumber}) for doc in detail.documents]
    assert len(batch) == 2
    recovery.recover(batch[0], tmp_path, "run-test", "测试操作员")
    assert (
        next(row for row in rows(engine, "SELECT * FROM task_tasks") if row["id"] == task_id)["status"]
        == "documents_pending"
    )
    recovery.recover(batch[1], tmp_path, "run-test", "测试操作员")
    assert (
        next(row for row in rows(engine, "SELECT * FROM task_tasks") if row["id"] == task_id)["status"]
        == "notify_pending"
    )


def test_cli_preview_blocks_apply_if_any_target_missing(recovery, tmp_path):
    assert preview(recovery, tmp_path, {"test": True}, "prod") == 2
    with pytest.raises(ApiError, match="预览环境"):
        apply(recovery, tmp_path, {"test": True}, "测试操作员")


def test_archived_modified_file_is_blocked_without_download(recovery, app_services, approved, engine):
    task_id = approved["id"]
    intended = target(app_services, task_id)
    order_id = int(app_services["tasks"].detail(task_id).documents[0].orderId)
    app_services["documents"].prepare(task_id, order_id, USER)
    before = rows(engine, "SELECT * FROM task_documents")[0]
    Path(before["archive_path"]).write_bytes(b"%PDF-1.4 manually replaced original")
    calls = len(recovery.contracts.calls)
    with pytest.raises(ApiError, match="原摘要不同|数据库摘要不同"):
        recovery.inspect(intended)
    assert rows(engine, "SELECT * FROM task_documents")[0] == before
    assert len(recovery.contracts.calls) == calls


def test_changed_source_is_blocked_before_download(recovery, app_services, approved, engine, ns):
    intended = target(app_services, approved["id"])
    save(ns, engine, bundle([purchase(amounts=("99.00", "20.00"))], [customs("870")]))
    with pytest.raises(ApiError, match="依据已变化|依据换版|重新审核"):
        recovery.inspect(intended)
    assert not recovery.contracts.calls
