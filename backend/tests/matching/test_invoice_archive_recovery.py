"""自动归档：连接类故障持续重试、终态判定、管理员重新归档、人工补传与启用开关。"""

import base64
from dataclasses import replace
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest
from backend.app import create_app
from backend.core.config import load_settings
from backend.core.errors import ApiError
from backend.integrations.contract_archive import ContractArchive
from backend.modules.matching.dto.invoice_archive_dto import InvoiceArchiveQuery
from backend.modules.matching.dto.invoice_file_dto import InvoiceFileUpload
from backend.modules.matching.policy.invoice_archive_policy import needs_manual, outcome
from backend.modules.matching.service.invoice_archive_service import InvoiceArchiveService
from backend.modules.matching.service.invoice_archive_worker import InvoiceArchiveWorker
from backend.modules.matching.service.invoice_file_service import InvoiceFileService
from backend.tests.matching.test_invoice_archive import job, pdf, retry
from backend.tests.matching_helpers import confirm_groups
from backend.tests.sync.test_lemon_detail_matching import OWNER, pull, target
from backend.tests.sync.test_lemon_detail_matching import flow as flow
from backend.tests.test_matching import engine as engine
from backend.tests.test_matching import ns as ns
from backend.tests.test_matching import reviewed as reviewed
from backend.tests.test_matching import world as world
from backend.tests.test_source_storage import rows
from fastapi.testclient import TestClient

NOW = datetime(2026, 12, 27, 8)


def allow(_actor, *, message=""):
    pass


@pytest.fixture
def queued(engine, reviewed, world, flow, tmp_path):
    """一张已比对通过、等待归档的发票；共享盘目录尚未连接。"""
    pull(flow)
    confirm_groups(world, target(engine), OWNER)
    share = tmp_path / "share"
    source = Mock()
    source.download.return_value = ("ticket.pdf", pdf(flow[0]["raw"]["Number"]))
    files = InvoiceFileService(engine, ContractArchive(share))
    return InvoiceArchiveWorker(files, source), source, share


def test_retry_hourly_without_limit():
    current, delays = {"attempts": 0}, []
    for _ in range(30):
        current = outcome(current, "retry", "柠檬云连接失败", NOW)
        assert current["status"] == "pending"
        delays.append(current["next_attempt_at"] - NOW)
    assert delays[:2] == [timedelta(minutes=1), timedelta(minutes=10)]
    assert set(delays[2:]) == {timedelta(hours=1)}


@pytest.mark.parametrize(
    "error, manual",
    [
        (ApiError(404, "暂无原件附件"), True),
        (ApiError(422, "票号不符"), True),
        (ApiError(409, "同名不同内容"), True),
        (ApiError(502, "连接异常"), False),
        (ApiError(503, "共享盘断开"), False),
        (ApiError(403, "账套未授权"), False),
        (ApiError(409, "账本忙", code="ledger_busy"), False),
        (ApiError(409, "行锁冲突", code="lock_conflict"), False),
        (ApiError(409, "数据已变化", code="archive_changed"), False),
    ],
)
def test_only_ticket_problems_need_manual_work(error, manual):
    assert needs_manual(error) is manual


def test_share_outage_recovers_without_manual_action(engine, queued):
    worker, source, share = queued
    for count in range(1, 9):
        retry(engine)
        worker.run_once()
        assert (job(engine)["status"], job(engine)["attempts"]) == ("pending", count)
    assert "共享盘" in job(engine)["reason"]
    # 共享盘断开时不反复登录柠檬云。
    source.download.assert_not_called()
    share.mkdir()
    retry(engine)
    worker.run_once()
    assert job(engine)["status"] == "saved" and len(list(share.rglob("*.pdf"))) == 1


def test_share_lost_while_writing_keeps_retrying(engine, queued):
    worker, source, share = queued
    share.mkdir()
    content = source.download.return_value

    def disconnect(_invoice):
        share.rmdir()
        return content

    source.download.side_effect = disconnect
    worker.run_once()
    assert job(engine)["status"] == "pending" and "共享盘保存失败" in job(engine)["reason"]
    assert not rows(engine, "SELECT * FROM matching_invoice_files")
    source.download.side_effect = None
    share.mkdir()
    retry(engine)
    worker.run_once()
    assert job(engine)["status"] == "saved"


def test_unexpected_error_is_retried(engine, queued):
    worker, source, share = queued
    share.mkdir()
    source.download.side_effect = RuntimeError("private-signature")
    worker.run_once()
    assert job(engine)["status"] == "pending" and "private" not in job(engine)["reason"]


def test_admin_restarts_failed_archive(engine, queued, flow):
    worker, source, share = queued
    share.mkdir()
    service = InvoiceArchiveService(engine, allow, enabled=True)
    waiting = service.list(InvoiceArchiveQuery(state="waiting"), OWNER)
    assert waiting.total == 1 and not waiting.rows[0].retry.allowed
    source.download.side_effect = ApiError(404, "柠檬云暂无原件附件")
    worker.run_once()
    listed = service.list(InvoiceArchiveQuery(), OWNER)
    (row,) = listed.rows
    assert listed.counts == {"failed": 1, "retrying": 0, "waiting": 0}
    assert row.number == flow[0]["raw"]["Number"] and row.seller
    assert row.stateLabel == "归档失败" and row.reason == "柠檬云暂无原件附件"
    assert row.retry.allowed and row.nextAttemptAt is None and row.updatedAt.endswith("Z")
    revision = job(engine)["revision"]
    assert service.retry(int(row.id), OWNER).state == "waiting"
    assert job(engine)["revision"] == revision + 1 and job(engine)["attempts"] == 0
    # 重复点击不会再开一轮。
    with pytest.raises(ApiError) as error:
        service.retry(int(row.id), OWNER)
    assert error.value.status == 409 and job(engine)["revision"] == revision + 1
    source.download.side_effect = None
    worker.run_once()
    assert job(engine)["status"] == "saved"
    assert service.list(InvoiceArchiveQuery(), OWNER).total == 0
    with pytest.raises(ApiError, match="已结束"):
        service.retry(int(row.id), OWNER)
    with pytest.raises(ApiError, match="不存在"):
        service.retry(int(row.id) + 1, OWNER)


def test_old_round_cannot_overwrite_restarted_job(engine, queued):
    worker, source, share = queued
    share.mkdir()
    source.download.side_effect = ApiError(502, "连接异常")
    worker.run_once()
    service = InvoiceArchiveService(engine, allow, enabled=True)
    retry(engine)

    def restart(_invoice):
        service.retry(job(engine)["id"], OWNER)
        raise ApiError(404, "柠檬云暂无原件附件")

    source.download.side_effect = restart
    worker.run_once()
    assert job(engine)["status"] == "pending" and job(engine)["attempts"] == 0


def test_manual_upload_clears_failure_without_download(engine, queued, flow):
    worker, source, share = queued
    share.mkdir()
    source.download.side_effect = ApiError(422, "缺少唯一 PDF 原件，请人工核实后上传")
    worker.run_once()
    assert job(engine)["status"] == "failed"
    number = flow[0]["raw"]["Number"]
    content = base64.b64encode(pdf(number)).decode()
    body = InvoiceFileUpload(files=[{"filename": f"{number}.pdf", "content": content}])
    assert worker.files.upload(body, OWNER).items[0].status == "saved"
    assert job(engine)["status"] == "pending"
    worker.run_once()
    assert job(engine)["status"] == "saved" and source.download.call_count == 1


def test_disabled_keeps_queue_and_blocks_retry(engine, queued):
    worker, source, share = queued
    share.mkdir()
    source.download.side_effect = ApiError(404, "柠檬云暂无原件附件")
    worker.run_once()
    service = InvoiceArchiveService(engine, allow, enabled=False)
    listed = service.list(InvoiceArchiveQuery(), OWNER)
    assert not listed.enabled and "INVOICE_AUTO_ARCHIVE_ENABLED" in listed.notice
    assert not listed.rows[0].retry.allowed
    with pytest.raises(ApiError, match="未开启"):
        service.retry(job(engine)["id"], OWNER)
    assert job(engine)["status"] == "failed"


def test_switch_defaults_off_and_rejects_typo(env):
    assert load_settings(env).invoice_auto_archive_enabled is False
    assert load_settings({**env, "INVOICE_AUTO_ARCHIVE_ENABLED": "true"}).invoice_auto_archive_enabled
    with pytest.raises(ValueError, match="INVOICE_AUTO_ARCHIVE_ENABLED"):
        load_settings({**env, "INVOICE_AUTO_ARCHIVE_ENABLED": "yes"})


@pytest.mark.parametrize("enabled", [False, True])
def test_http_admin_only_and_worker_follows_switch(context, engine, enabled):
    settings = replace(context.settings, invoice_auto_archive_enabled=enabled)
    app = create_app(settings, context.ns, engine)
    path = "/api/matching/invoice-archives"
    with TestClient(app) as client:
        assert (app.state.invoice_archive_worker.thread is not None) is enabled
        assert client.get(path).status_code == 401
        headers = {"Origin": settings.origin}
        body = {"username": "admin", "password": settings.admin_password}
        assert client.post("/api/session", headers=headers, json=body).status_code == 200
        result = client.get(path, params={"state": "retrying", "page": "1"})
        assert result.status_code == 200 and result.json()["enabled"] is enabled
        assert client.get(path, params={"state": "saved"}).status_code == 400
        assert client.post(f"{path}/999/retry", headers=headers, json={}).status_code == 404
        # 有比对页面权限但不是系统管理员时仍由后端拒绝。
        app.state.identity.roles_of = lambda _actor: ["finance"]
        service = InvoiceArchiveService(engine, app.state.identity.require_admin, enabled=enabled)
        for call in (
            lambda: service.list(InvoiceArchiveQuery(), "fs:1"),
            lambda: service.retry(1, "fs:1"),
        ):
            with pytest.raises(ApiError, match="仅系统管理员") as error:
                call()
            assert error.value.status == 403
