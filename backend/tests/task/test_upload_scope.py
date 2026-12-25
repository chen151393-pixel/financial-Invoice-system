"""用隔离数据库及临时目录验证详情上传范围、合并成员、后台重试与跨柜。"""

import base64
from pathlib import Path
from uuid import uuid4

import pytest
from backend.core.errors import ApiError
from backend.modules.matching.dto.invoice_file_dto import InvoiceFileUpload
from backend.modules.source.public import SourceDirectory
from backend.modules.task.dto.signed_contract_dto import SignedContractUpload
from backend.modules.task.dto.signed_upload_dto import (
    CreateSignedUpload,
    RetrySignedUpload,
    SignedUploadChunk,
)
from backend.modules.task.public import TaskUploadScope
from backend.modules.task.service.signed_contract_service import SignedContractService
from backend.modules.task.service.signed_upload_service import SignedUploadService
from backend.modules.task.service.signed_upload_store import SignedUploadStore
from backend.modules.task.service.signed_upload_worker import SignedUploadWorker
from backend.tests.invoice_files import invoice
from backend.tests.test_matching import FLUID, INK, confirm_group, import_invoices, invoice_id
from backend.tests.test_matching_after_task import existing
from backend.tests.test_matching_invoice_files import NUMBER, PDF, confirm_all
from backend.tests.test_matching_invoice_files import app_services as app_services
from backend.tests.test_matching_invoice_files import files as files
from backend.tests.test_matching_invoice_files import imported as imported
from backend.tests.test_matching_invoice_files import ns as ns
from backend.tests.test_matching_invoice_files import world as world
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import bundle, customs, purchase, rows, save
from backend.tests.test_task import USER, approve, task_rows
from pydantic import ValidationError
from sqlalchemy import text

CONTENT = base64.b64encode(PDF).decode()
SECOND = "26000000000000006602"


@pytest.fixture
def engine(schema_engine):
    return schema_engine


def scopes(engine):
    ids = [str(row["id"]) for row in task_rows(engine)]
    return TaskUploadScope(taskId=ids[0]), TaskUploadScope(taskId=ids[0], memberIds=ids)


@pytest.fixture
def two(ns, engine, app_services, imported):
    save(ns, engine, bundle([purchase("201", "871")], [customs("871")]))
    approve(app_services, "CD871")
    return scopes(engine)


def ticket(name, scope, number=""):
    return InvoiceFileUpload(taskScope=scope, files=[dict(filename=name, content=CONTENT, invoiceNo=number)])


def test_invoice_candidates_are_limited_before_matching_and_manual_retry(engine, files, world, imported, two):
    single, group = two
    import_invoices(world, [invoice(SECOND, [INK, FLUID], remark="SUB-201")])
    confirm_all(world, imported)
    confirm_all(world, invoice_id(engine, SECOND))
    for body in [ticket(f"{SECOND}.pdf", single), ticket("补填.pdf", single, SECOND)]:
        result = files.upload(body, USER, line="trade").items[0]
        assert result.status == "unmatched" and "当前任务" in result.reason
    assert not rows(engine, "SELECT * FROM matching_invoice_files")
    assert not list(files.archive.root.iterdir())
    both = f"{NUMBER}_{SECOND}.pdf"
    assert files.upload(ticket(both, None), USER).items[0].status == "ambiguous"
    result = files.upload(ticket(both, single), USER, line="trade").items[0]
    assert result.status == "saved" and result.invoiceNumber == NUMBER
    result = files.upload(ticket("补填.pdf", group, SECOND), USER, line="trade").items[0]
    assert result.status == "saved" and "CD871" in result.archivePaths[0]
    with engine.begin() as connection:
        connection.execute(text("UPDATE matching_allocations SET verification_status='needs_review'"))
    assert files.upload(ticket(both, group), USER, line="trade").items[0].status == "unmatched"


def test_changed_invoice_during_archive_does_not_register_success(
    engine, files, world, imported, monkeypatch
):
    single, _ = scopes(engine)
    confirm_all(world, imported)
    original = files.archive.save_file

    def change_after_write(*args):
        result = original(*args)
        with engine.begin() as connection:
            connection.execute(text("UPDATE matching_allocations SET verification_status='needs_review'"))
        return result

    monkeypatch.setattr(files.archive, "save_file", change_after_write)
    item = files.upload(ticket(f"{NUMBER}.pdf", single), USER, line="trade").items[0]
    assert item.status == "conflict" and "未登记" in item.reason
    assert not rows(engine, "SELECT * FROM matching_invoice_files")


def test_one_invoice_multiple_declarations(ns, engine, world, files):
    target = existing(
        world, engine, number=NUMBER, lines=[("墨水", "个", "40", "241.00", "0")], remark="SUB-200 SUB-201"
    )
    orders = [purchase("200", "870"), purchase("201", "871")]
    declarations = [customs("870"), customs("871")]
    for order in orders:
        order[2][1][1]["custrecord_swc_subpo_item_bgname"] = "墨水"
    for declaration in declarations:
        declaration[2][1][1]["custrecord_swc_delare_name"] = "墨水"
    save(ns, engine, bundle(orders, declarations))
    for number in ("CD870", "CD871"):
        approve(world, number, "合并品名")
    confirm_group(world, target, "一票多柜")
    for scope in scopes(engine):
        item = files.upload(ticket(f"{NUMBER}.pdf", scope), USER, line="trade").items[0]
        assert item.status == "saved"
        assert {Path(p).parent.name for p in item.archivePaths} == {"CD870_REAL870", "CD871_REAL871"}
        assert all(Path(p).read_bytes() == PDF for p in item.archivePaths)
    assert len(rows(engine, "SELECT * FROM matching_invoice_files")) == 2


def test_scope_cannot_be_widened_or_replayed_across_lines(two, files, engine, tmp_path):
    single, group = two
    jobs = SignedUploadService(engine, SignedUploadStore(tmp_path / "spool"))
    with pytest.raises(ValidationError):
        TaskUploadScope(taskId=single.taskId, memberIds=[])
    with pytest.raises(ValidationError):
        TaskUploadScope(taskId=single.taskId, memberIds=[single.taskId] * 2)
    for scope, line in [
        (single, "ecommerce"),
        (TaskUploadScope(taskId=single.taskId, memberIds=[single.taskId]), "trade"),
        (TaskUploadScope(taskId=single.taskId, memberIds=group.memberIds + ["9999"]), "trade"),
        (TaskUploadScope(taskId=single.taskId, memberIds=group.memberIds, completed=True), "trade"),
    ]:
        with pytest.raises(ApiError):
            files.upload(ticket(f"{NUMBER}.pdf", scope), USER, line=line)
        manifest = CreateSignedUpload(
            requestId=uuid4(), taskScope=scope, files=[dict(filename="a.pdf", size=1)]
        )
        with pytest.raises(ApiError):
            jobs.create(manifest, USER, line=line)
    assert not rows(engine, "SELECT * FROM task_signed_upload_jobs")


def test_signed_scope_survives_worker_restart_and_manual_retry(two, engine, files, tmp_path):
    single, group = two
    contracts = SignedContractService(engine, SourceDirectory(engine), files.archive)
    store = SignedUploadStore(tmp_path / "spool")
    jobs = SignedUploadService(engine, store)

    def run():
        SignedUploadWorker(engine, store, contracts, authorize=lambda user, line: None).run_once()
        return jobs.get(batch.id, USER, line="trade").items[0]

    manifest = CreateSignedUpload(
        requestId=uuid4(), taskScope=single, files=[dict(filename="SUB-201.pdf", size=len(PDF))]
    )
    batch = jobs.create(manifest, USER, line="trade")
    with pytest.raises(ApiError, match="任务范围"):
        jobs.create(manifest.model_copy(update={"taskScope": group}), USER, line="trade")
    file_id = batch.items[0].id
    jobs.chunk(batch.id, file_id, SignedUploadChunk(offset=0, content=CONTENT), USER, line="trade")
    assert run().status == "unmatched"
    jobs.retry(batch.id, file_id, RetrySignedUpload(orderNo="SUB-201"), USER, line="trade")
    assert run().status == "unmatched"
    assert not list(files.archive.root.iterdir())
    jobs.retry(batch.id, file_id, RetrySignedUpload(orderNo="SUB-200"), USER, line="trade")
    item = run()
    assert item.status == "saved" and "CD870" in item.archivePath
    body = SignedContractUpload(
        taskScope=single,
        files=[dict(filename="SUB-2001.pdf", content=CONTENT), dict(filename="SUB-201.pdf", content=CONTENT)],
    )
    assert [i.status for i in contracts.upload(body, USER, line="trade").items] == ["unmatched", "unmatched"]
    body.taskScope = group
    item = contracts.upload(body, USER, line="trade").items[1]
    assert item.status == "saved" and "CD871" in item.archivePath


def test_queued_group_does_not_expand_after_creation(ns, engine, app_services, files, imported, tmp_path):
    _, group = scopes(engine)
    store = SignedUploadStore(tmp_path / "spool")
    jobs = SignedUploadService(engine, store)
    manifest = CreateSignedUpload(
        requestId=uuid4(), taskScope=group, files=[dict(filename="SUB-201.pdf", size=len(PDF))]
    )
    batch = jobs.create(manifest, USER, line="trade")
    save(ns, engine, bundle([purchase("201", "871")], [customs("871")]))
    approve(app_services, "CD871")
    jobs.chunk(batch.id, batch.items[0].id, SignedUploadChunk(offset=0, content=CONTENT), USER, line="trade")
    contracts = SignedContractService(engine, SourceDirectory(engine), files.archive)
    SignedUploadWorker(engine, store, contracts, authorize=lambda user, line: None).run_once()
    assert jobs.get(batch.id, USER, line="trade").items[0].status == "unmatched"
    assert not rows(engine, "SELECT * FROM task_signed_contracts")
    with pytest.raises(ApiError, match="范围已变化"):
        jobs.create(manifest.model_copy(update={"requestId": uuid4()}), USER, line="trade")


def _set_status(engine, task_id, status):
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE task_tasks SET status = :status WHERE id = :id"),
            {"status": status, "id": int(task_id)},
        )


def _batch(jobs, scope, line="trade"):
    body = CreateSignedUpload(
        requestId=uuid4(), taskScope=scope, files=[dict(filename="SUB-201.pdf", size=1)]
    )
    return jobs.create(body, USER, line=line)


def test_members_completed_by_earlier_uploads_keep_the_open_dialog_usable(two, engine, tmp_path):
    single, group = two
    jobs = SignedUploadService(engine, SignedUploadStore(tmp_path / "spool"))
    first, second = group.memberIds
    _set_status(engine, first, "completed")
    assert _batch(jobs, group).phase
    # 只带已完结成员而漏掉仍在进行的任务，不是原详情范围。
    with pytest.raises(ApiError, match="范围已变化"):
        _batch(jobs, TaskUploadScope(taskId=first, memberIds=[first]))
    _set_status(engine, second, "completed")
    assert _batch(jobs, group).phase
    with pytest.raises(ApiError):
        _batch(jobs, group, line="ecommerce")
    _set_status(engine, second, "superseded")
    with pytest.raises(ApiError, match="范围已变化"):
        _batch(jobs, group)


@pytest.mark.parametrize(
    ("name", "status"),
    [
        ("SUB-200-20261026.pdf", "saved"),
        ("SUB-200signed.pdf", "saved"),
        ("SUB-200回签.pdf", "saved"),
        ("SUB-200-1.pdf", "unmatched"),
        ("SUB-200-2026102.pdf", "unmatched"),
        ("SUB-2009.pdf", "unmatched"),
        ("SUB-200A.pdf", "unmatched"),
        ("SUB-200A与SUB-200.pdf", "saved"),
    ],
)
def test_scoped_filename_suffix_and_longer_numbers_outside_scope(two, engine, files, name, status):
    single, _ = two
    # 范围外真实存在的更长单号，即使后缀是字母也不能归到当前任务。
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE source_purchase_orders SET order_no = 'SUB-200A' WHERE order_no = 'SUB-201'")
        )
    contracts = SignedContractService(engine, SourceDirectory(engine), files.archive)
    body = SignedContractUpload(taskScope=single, files=[dict(filename=name, content=CONTENT)])
    item = contracts.upload(body, USER, line="trade").items[0]
    assert item.status == status
    assert status != "saved" or item.orderNumber == "SUB-200"


def test_sync_upload_keeps_saved_results_when_a_later_file_conflicts(two, engine, files, monkeypatch):
    _, group = two
    original, saved = files.archive.save_file, []

    def supersede_during_second(*args):
        result = original(*args)
        saved.append(result)
        if len(saved) == 2:
            _set_status(engine, group.memberIds[1], "superseded")
        return result

    monkeypatch.setattr(files.archive, "save_file", supersede_during_second)
    contracts = SignedContractService(engine, SourceDirectory(engine), files.archive)
    names = ("SUB-200.pdf", "SUB-201.pdf")
    body = SignedContractUpload(
        taskScope=group, files=[dict(filename=name, content=CONTENT) for name in names]
    )
    items = contracts.upload(body, USER, line="trade").items
    assert [item.status for item in items] == ["saved", "failed"] and "范围已变化" in items[1].reason
    assert [r["order_no"] for r in rows(engine, "SELECT order_no FROM task_signed_contracts")] == ["SUB-200"]
