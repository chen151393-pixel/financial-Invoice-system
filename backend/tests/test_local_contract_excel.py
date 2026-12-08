"""本地生成的 Excel 沿用任务归档、失败重试与历史 PDF 保留。"""

from datetime import datetime
from pathlib import Path

import pytest
from backend.core.errors import ApiError
from backend.modules.source.mapper.contract_excel_mapper import render
from backend.modules.source.policy import contract_excel_policy
from backend.modules.source.policy.contract_excel_policy import view
from backend.tests.source.test_contract_excel import raw as raw
from backend.tests.test_source_storage import rows
from backend.tests.test_task import USER, prepare_all
from backend.tests.test_task import app_services as app_services
from backend.tests.test_task import approved as approved
from backend.tests.test_task import engine as engine
from backend.tests.test_task import ns as ns


def use_excel(services, raw):
    original = services["contracts"].download

    def download(number, *args):
        prior = original(number, *args)
        raw["head"]["name"] = number
        fields = view(raw)

        return {
            **prior,
            "content": render(fields),
            "filename": "contract.xlsx",
            "extension": ".xlsx",
            "format": "xlsx",
        }

    services["contracts"].download = download


def test_local_xls_archived_in_existing_folder_and_not_downloaded_twice(engine, app_services, approved, raw):
    use_excel(app_services, raw)
    detail = prepare_all(app_services, approved["id"])
    doc = detail.documents[0]
    path = Path(doc.archivePath)
    assert doc.filename.endswith(".xlsx") and path.name == doc.filename
    assert path.parent.name == "CD870_REAL870" and path.parent.parent.name == "2026年09月"
    assert path.read_bytes().startswith(b"PK")
    assert detail.task.status == "notify_pending"
    count = len(app_services["contracts"].calls)
    app_services["documents"].prepare(approved["id"], int(doc.orderId), USER)
    assert len(app_services["contracts"].calls) == count


def test_archive_failure_retries_same_xls_with_first_identity_and_digest(
    engine, app_services, approved, raw, monkeypatch
):
    use_excel(app_services, raw)
    service = app_services["documents"]
    order = int(app_services["tasks"].detail(approved["id"]).documents[0].orderId)

    def unavailable(*args):
        raise ApiError(503, "隔离共享盘不可用")

    with monkeypatch.context() as patch:
        patch.setattr(service.archive, "save", unavailable)
        with pytest.raises(ApiError, match="共享盘"):
            service.prepare(approved["id"], order, USER)
    first = rows(engine, "SELECT * FROM task_documents")[0]
    assert first["status"] == "failed" and first["filename"].endswith(".xlsx")
    service.prepare(approved["id"], order, USER)
    saved = rows(engine, "SELECT * FROM task_documents")[0]
    assert (
        saved["status"] == "archived"
        and saved["sha256"] == first["sha256"]
        and saved["created_at"] == first["created_at"]
    )


def test_previously_archived_pdf_is_preserved_when_local_excel_enabled(engine, app_services, approved, raw):
    detail = prepare_all(app_services, approved["id"])
    doc = detail.documents[0]
    path = Path(doc.archivePath)
    before = path.read_bytes()
    use_excel(app_services, raw)
    count = len(app_services["contracts"].calls)
    again = app_services["documents"].prepare(approved["id"], int(doc.orderId), USER)
    assert again.documents[0].filename == doc.filename and path.read_bytes() == before
    assert len(app_services["contracts"].calls) == count and not list(path.parent.glob("*.xlsx"))


def test_failed_legacy_pdf_cannot_silently_replace_its_first_digest_with_excel(
    engine, app_services, approved, raw, monkeypatch
):
    service = app_services["documents"]
    order = int(app_services["tasks"].detail(approved["id"]).documents[0].orderId)

    def unavailable(*args):
        raise ApiError(503, "隔离共享盘不可用")

    with monkeypatch.context() as patch:
        patch.setattr(service.archive, "save", unavailable)
        with pytest.raises(ApiError, match="共享盘"):
            service.prepare(approved["id"], order, USER)
    first = rows(engine, "SELECT * FROM task_documents")[0]
    use_excel(app_services, raw)
    with pytest.raises(ApiError, match="首次获取"):
        service.prepare(approved["id"], order, USER)
    unchanged = rows(engine, "SELECT * FROM task_documents")[0]
    assert unchanged["sha256"] == first["sha256"] and unchanged["filename"].endswith(".pdf")
    assert not list(service.archive.root.rglob("*.xlsx"))


def test_next_day_generation_does_not_overwrite_first_download(
    engine, app_services, approved, raw, monkeypatch
):
    class Clock:
        day = 7

        @classmethod
        def now(cls, tz):
            return datetime(2026, 12, cls.day, 12, tzinfo=tz)

    monkeypatch.setattr(contract_excel_policy, "datetime", Clock)
    use_excel(app_services, raw)
    service = app_services["documents"]
    order = int(app_services["tasks"].detail(approved["id"]).documents[0].orderId)
    with monkeypatch.context() as patch:

        def unavailable(*args):
            raise ApiError(503, "隔离共享盘不可用")

        patch.setattr(service.archive, "save", unavailable)
        with pytest.raises(ApiError, match="共享盘"):
            service.prepare(approved["id"], order, USER)
    first = rows(engine, "SELECT * FROM task_documents")[0]
    Clock.day = 8
    with pytest.raises(ApiError, match="首次获取"):
        service.prepare(approved["id"], order, USER)
    assert rows(engine, "SELECT * FROM task_documents")[0]["sha256"] == first["sha256"]
