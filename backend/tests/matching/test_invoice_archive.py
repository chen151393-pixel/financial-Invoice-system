"""两版拉票、比对、异步归档和复核失效。模拟柠檬云，实际写隔离共享目录。"""

from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from backend.core.errors import ApiError
from backend.integrations.contract_archive import ContractArchive
from backend.modules.matching.dto.matching_dto import CancelBody
from backend.modules.matching.public import InvoiceMatchingChanged
from backend.modules.matching.service.invoice_archive_worker import InvoiceArchiveWorker
from backend.modules.matching.service.invoice_file_service import InvoiceFileService
from backend.modules.sync.service.lemon_attachment_service import LemonAttachmentService
from backend.tests.matching_helpers import confirm_groups
from backend.tests.sync.test_lemon_detail_matching import (
    OWNER,
    pull,
    target,
)
from backend.tests.sync.test_lemon_detail_matching import flow as flow
from backend.tests.test_matching import engine as engine
from backend.tests.test_matching import ns as ns
from backend.tests.test_matching import reviewed as reviewed
from backend.tests.test_matching import world as world
from backend.tests.test_source_storage import rows
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import text


def pdf(number):
    output = BytesIO()
    page = Canvas(output)
    page.drawString(20, 120, number)
    page.save()
    return output.getvalue()


def job(engine):
    jobs = rows(engine, "SELECT * FROM matching_invoice_archive_jobs")
    assert len(jobs) == 1
    return jobs[0]


def retry(engine):
    with engine.begin() as connection:
        connection.execute(text("UPDATE matching_invoice_archive_jobs SET next_attempt_at='2020-01-01'"))


def test_confirm_then_archive_after_restart(engine, reviewed, world, flow, tmp_path):
    pull(flow)
    assert not rows(engine, "SELECT * FROM matching_invoice_archive_jobs")
    invoice_id = target(engine)
    accounts = flow[1].accounts
    number = flow[0]["raw"]["Number"]
    pro = bool(accounts.client.professional_accounts("private-user-token"))
    raw = pdf(number)
    calls = []

    def download(token, asid, invoice, *, professional):
        assert token == "private-user-token" and asid == "21" and professional == pro
        assert invoice["invoice_type"] == 1170 and invoice["invoice_no"] == number
        calls.append(invoice["id"])
        if len(calls) == 1:
            raise ApiError(503, "模拟超时")
        return "original.pdf", raw

    accounts.client.invoice_attachment = download
    # 账套选择随后改变，仍须按原命名空间查找附件。
    with engine.begin() as connection:
        connection.execute(text("UPDATE sync_lemon_bindings SET selected_asid=NULL"))
    confirm_groups(world, invoice_id, OWNER)
    assert job(engine)["status"] == "pending" and not calls
    files = InvoiceFileService(engine, ContractArchive(tmp_path))
    source = LemonAttachmentService(accounts)
    InvoiceArchiveWorker(files, source).run_once()
    assert job(engine)["attempts"] == 1 and "模拟超时" in job(engine)["reason"]
    assert not rows(engine, "SELECT * FROM matching_invoice_files")
    worker = InvoiceArchiveWorker(files, source)
    worker.run_once()
    assert calls == [invoice_id]
    retry(engine)
    worker.run_once()
    assert job(engine)["status"] == "saved"
    (saved,) = rows(engine, "SELECT * FROM matching_invoice_files")
    path = Path(saved["archive_path"])
    assert saved["uploaded_by"] == "柠檬云自动归档" and saved["original_filename"] == "original.pdf"
    assert path.parent.name == "CD870_REAL870" and path.name == f"发票_{number}.pdf"
    assert path.read_bytes() == raw
    detail = world["tasks"].detail(reviewed["id"])
    assert detail.invoiceFiles.archiveStatus == "ready"
    with engine.begin() as connection:
        flow[2].publish(connection, InvoiceMatchingChanged((invoice_id,), OWNER, "重放"))
    worker.run_once()
    assert job(engine)["status"] == "saved" and calls == [invoice_id, invoice_id]
    assert rows(engine, "SELECT * FROM matching_invoice_files") == [saved]


def test_wrong_ticket_stops_at_once_and_changes_are_rechecked(engine, reviewed, world, flow, tmp_path):
    pull(flow)
    confirm_groups(world, target(engine), OWNER)
    source = Mock()
    files = InvoiceFileService(engine, ContractArchive(tmp_path))
    worker = InvoiceArchiveWorker(files, source)
    source.download.return_value = ("bad.pdf", pdf("99999999999999999999"))
    worker.run_once()
    assert job(engine)["status"] == "failed" and "票号" in job(engine)["reason"]
    assert job(engine)["attempts"] == 1 and job(engine)["next_attempt_at"] is None
    retry(engine)
    worker.run_once()
    assert source.download.call_count == 1
    with engine.begin() as connection:
        flow[2].publish(connection, InvoiceMatchingChanged((target(engine),), OWNER, "重新核实"))

    def change(invoice):
        with engine.begin() as connection:
            connection.execute(text("UPDATE matching_allocations SET verification_status='needs_review'"))
        return "file.pdf", pdf(invoice["invoice_no"])

    source.download.side_effect = change
    worker.run_once()
    assert not list(tmp_path.rglob("*.pdf"))
    assert not rows(engine, "SELECT * FROM matching_invoice_files")
    # 登记前复核到数据变化不算票面问题，下一轮按最新分配判断后跳过。
    assert job(engine)["status"] == "pending"
    retry(engine)
    worker.run_once()
    assert job(engine)["status"] == "skipped" and source.download.call_count == 2


def test_replaced_version_cannot_write(engine, reviewed, world, flow, tmp_path):
    pull(flow)
    confirm_groups(world, target(engine), OWNER)
    flow[0]["raw"]["Detail"]["invoiceEntries"][0]["quality"] = "11"
    assert pull(flow)["result"]["updated"] == 1
    source = Mock()
    InvoiceArchiveWorker(InvoiceFileService(engine, ContractArchive(tmp_path)), source).run_once()
    source.download.assert_not_called()
    assert job(engine)["status"] == "skipped"
    assert not rows(engine, "SELECT * FROM matching_invoice_files")


def test_rollback_and_cancel_before_worker(engine, reviewed, world, flow, tmp_path):
    pull(flow)
    key = target(engine)
    service = world["allocations"]
    reject = True

    def fail_after_queue(connection, event):
        if reject:
            assert connection.scalar(text("SELECT COUNT(*) FROM matching_invoice_archive_jobs")) == 1
            raise ApiError(409, "模拟比对回滚")

    service.events.subscribe(InvoiceMatchingChanged, fail_after_queue)
    with pytest.raises(ApiError, match="模拟比对回滚"):
        confirm_groups(world, key, OWNER)
    assert not rows(engine, "SELECT * FROM matching_invoice_archive_jobs")
    reject = False
    confirm_groups(world, key, OWNER)
    for row in rows(engine, "SELECT id FROM matching_allocations WHERE status='confirmed'"):
        service.cancel(row["id"], CancelBody(reason="撤销关联"), OWNER)
    source = Mock()
    InvoiceArchiveWorker(InvoiceFileService(engine, ContractArchive(tmp_path)), source).run_once()
    source.download.assert_not_called()
    assert job(engine)["status"] == "skipped"
