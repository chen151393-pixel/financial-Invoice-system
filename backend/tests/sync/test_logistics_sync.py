"""隔离数据库与 HTTP 替身验证当前状态分页、完整轮次对账和版本留存。"""

from copy import deepcopy
from datetime import datetime, timedelta
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from backend.app import create_app, create_events
from backend.core.errors import ApiError
from backend.core.schema import schema_metadata
from backend.integrations.logistics.client import LogisticsClient
from backend.modules.source.entity.logistics_declaration import logistics_declarations, logistics_versions
from backend.modules.source.service.logistics_declaration_service import LogisticsDeclarationService
from backend.modules.sync.dto.logistics_dto import LogisticsPlan, LogisticsPull
from backend.modules.sync.entity.logistics_job import logistics_jobs, logistics_pages
from backend.modules.sync.public import LogisticsSnapshotCompleted
from backend.modules.sync.service.logistics_job_service import LogisticsJobService
from backend.modules.sync.service.logistics_plan_service import LogisticsPlanService
from backend.modules.sync.service.logistics_worker import LogisticsWorker
from pydantic import ValidationError
from sqlalchemy import event, func, select


def record(identifier="d1", version="v1", container="CN-001", loading_date="2026-12-09"):
    return {
        "declarationId": sha256(identifier.encode()).hexdigest(),
        "versionId": sha256(version.encode()).hexdigest(),
        "returnVersionId": sha256(version.encode()).hexdigest(),
        "versionNo": 2 if version == "v2" else 1,
        "containerNo": container,
        "actualLoadingDate": loading_date,
        "declarationNo": "001234567890123456",
        "customsTitle": "甲抬头",
        "scopeKey": "group-1",
        "confirmedAt": "2026-12-09T02:00:00.000Z",
        "publishedAt": "2026-12-09T03:00:00.000Z",
        "importedAt": None,
        "priceEditedAt": None,
        "header": {"grossWeight": "12.00", "netWeight": "10.00", "tradeTerm": "FOB", "packageCount": "2"},
        "rows": [
            {
                "sequence": "01",
                "hsCode": "0012345678",
                "declarationName": "商品及规格原文",
                "quantity": "3",
                "declarationUnit": "件",
                "unitPrice": "1.333",
                "totalAmount": "4.01",
                "currency": "USD",
                "sku": None,
                "mergedSkus": ["s1", "s2"],
                "netWeight": None,
            }
        ],
    }


def page(records, more=False, cursor=None):
    return {"requestId": "upstream-request", "data": records, "page": {"hasMore": more, "nextCursor": cursor}}


@pytest.fixture
def flow(context):
    context.settings.logistics_base_url = "https://logistics.example.test"
    context.settings.logistics_api_token = "independent-logistics-key-32-characters"
    responses, calls = [], []

    def respond(request):
        calls.append(request)
        response = responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response if isinstance(response, httpx.Response) else httpx.Response(200, json=response)

    def require_admin(owner):
        if owner != "admin":
            raise ApiError(403, "仅系统管理员可操作物流同步")

    client = LogisticsClient(context.settings, httpx.MockTransport(respond))
    jobs = LogisticsJobService(context.engine, client, create_events(), require_admin)
    plans = LogisticsPlanService(jobs)
    sources = LogisticsDeclarationService(context.engine, jobs.scope, require_admin)
    return SimpleNamespace(
        jobs=jobs, plans=plans, sources=sources, responses=responses, calls=calls, context=context
    )


def start(flow, container="", request_id=None, limit=20, start_date=None, end_date=None):
    body = LogisticsPull(
        requestId=request_id or str(uuid4()),
        containerNo=container,
        limit=limit,
        startDate=start_date,
        endDate=end_date,
    )
    return flow.jobs.start("admin", body)


def run(flow, records, container=""):
    flow.responses.append(page(records))
    job = start(flow, container)
    assert flow.jobs.step()
    return flow.jobs.read("admin", job["requestId"])


def count(flow, table):
    with flow.context.engine.connect() as connection:
        return connection.scalar(select(func.count()).select_from(table))


def test_empty_intermediate_page_and_record_limit_resume_from_checkpoint(flow):
    flow.responses.extend(
        [page([], True, "opaque +/=&中"), page([record()], True, "second"), page([record("d2")])]
    )
    job = start(flow, "CN-001", limit=1)
    assert flow.jobs.step()
    assert count(flow, logistics_declarations) == 0
    assert count(flow, logistics_pages) == 1
    resumed = LogisticsJobService(
        flow.context.engine, flow.jobs.client, create_events(), flow.jobs.require_admin
    )
    assert resumed.step()
    assert resumed.step()
    result = resumed.read("admin", job["requestId"])
    assert result["phase"] == "completed" and result["read"] == 2 and result["pages"] == 3
    assert {key: result["result"][key] for key in ("created", "updated", "missing", "invoicingFailed")} == {
        "created": 2,
        "updated": 0,
        "missing": 0,
        "invoicingFailed": 2,
    }
    assert flow.calls[0].url.params == httpx.QueryParams({"containerNo": "CN-001", "limit": "1"})
    assert flow.calls[1].url.params["cursor"] == "opaque +/=&中"
    assert flow.calls[1].headers["authorization"] == "Bearer independent-logistics-key-32-characters"
    assert flow.calls[1].headers["cache-control"] == "no-store"
    saved = flow.sources.list("admin", "", 1, 20)
    assert saved["total"] == 2  # 相同真实报关号的不同资料不能合并。
    detail = flow.sources.detail("admin", saved["items"][0]["id"])
    raw = detail["declaration"]["snapshot"]["rows"][0]
    assert raw["sequence"] == "01" and raw["hsCode"] == "0012345678"
    assert raw["totalAmount"] == "4.01" and raw["unitPrice"] == "1.333" and raw["sku"] is None
    assert count(flow, logistics_versions) == 2
    assert count(flow, schema_metadata.tables["task_tasks"]) == 0
    assert count(flow, schema_metadata.tables["invoice_headers"]) == 0
    # 新一轮不使用上轮游标，不以数量乘单价覆盖原总价。
    repeated = run(flow, [record(), record("d2")])["result"]
    assert (repeated["created"], repeated["updated"], repeated["missing"], repeated["invoicingFailed"]) == (
        0,
        0,
        0,
        2,
    )
    assert "cursor" not in flow.calls[-1].url.params
    assert count(flow, logistics_versions) == 2


def test_correction_disappearance_restoration_and_container_scoped_reconciliation(flow):
    run(flow, [record(), record("d2", container="CN-002")])
    correction = record(version="v2")
    correction["rows"][0]["quantity"] = "4"
    corrected = run(flow, [correction], "CN-001")["result"]
    assert (
        corrected["created"],
        corrected["updated"],
        corrected["missing"],
        corrected["invoicingFailed"],
    ) == (0, 1, 0, 1)
    rows = flow.sources.list("admin", "CN-001", 1, 20)["items"]
    assert rows[0]["review_required"] and rows[0]["revision"] == 2
    assert run(flow, [], "CN-001")["result"]["missing"] == 1
    assert flow.sources.list("admin", "CN-002", 1, 20)["items"][0]["is_active"]
    assert run(flow, [correction], "CN-001")["result"]["updated"] == 1
    detail = flow.sources.detail("admin", rows[0]["id"])
    assert [item["version_id"] for item in detail["history"]] == [
        record(version="v2")["versionId"],
        record()["versionId"],
    ]
    assert [item["kind"] for item in detail["checks"]] == ["restored", "missing"]
    assert detail["declaration"]["revision"] == 2
    assert detail["declaration"]["review_required"]
    assert run(flow, [correction], "CN-001")["result"]["updated"] == 0


def test_full_schedule_includes_old_loading_date_and_repeated_scan_only_marks_seen(flow):
    initial = flow.plans.configuration("admin")["plan"]
    assert initial["times"] == ["02:00"] and initial["lookbackDays"] is None and not initial["enabled"]
    saved = flow.plans.save("admin", LogisticsPlan(revision=0, enabled=True))["plan"]
    due = datetime.fromisoformat(saved["nextRunAt"].removesuffix("Z"))
    assert due.hour == 18 and due.minute == 0 and saved["lookbackDays"] is None
    old = record(loading_date="2020-01-01")
    old["rows"][0]["sources"] = [{"packingLineId": "line-1", "purchaseOrderNo": "PO-1"}]
    flow.responses.extend([page([old]), page([old]), page([old])])
    flow.plans.tick(due)
    assert flow.jobs.step()
    assert flow.calls[-1].url.params == httpx.QueryParams({"limit": "20"})
    before = flow.sources.list("admin", "", 1, 20)["items"][0]
    writes = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        sql = statement.lower()
        if "source_logistics_" in sql and sql.startswith(("update", "delete", "insert")):
            writes.append(sql)

    event.listen(flow.context.engine, "before_cursor_execute", capture)
    try:
        for day in (1, 2):
            flow.plans.tick(due + timedelta(days=day))
            assert flow.jobs.step()
            assert flow.calls[-1].url.params == httpx.QueryParams({"limit": "20"})
            result = flow.jobs.list("admin", 1, 20)["items"][0]["result"]
            assert result["created"] == result["updated"] == result["missing"] == 0
            assert result["unchanged"] == 1
            assert result["invoicingFailed"] == 1
    finally:
        event.remove(flow.context.engine, "before_cursor_execute", capture)
    assert len(writes) == 2
    assert all(
        sql.startswith("update source_logistics_declarations set last_job_id=? where") for sql in writes
    )
    after = flow.sources.list("admin", "", 1, 20)["items"][0]
    assert after["last_job_id"] != before["last_job_id"] and after["updated_at"] == before["updated_at"]
    assert count(flow, logistics_versions) == 1 and after["is_active"]


@pytest.mark.parametrize("defaults_first", [False, True])
def test_ordinary_invoice_defaults_preserve_snapshot_and_restore_without_review(flow, defaults_first):
    old = record()
    old["rows"].append(dict(old["rows"][0], sequence="02"))
    new = deepcopy(old)
    for row in new["rows"]:
        row.update(extraType=None, invoiceRequired=True)
    first, second = (new, old) if defaults_first else (old, new)
    run(flow, [first])
    key = flow.sources.list("admin", "", 1, 20)["items"][0]["id"]
    original = flow.sources.detail("admin", key)["declaration"]
    result = run(flow, [second])["result"]
    assert (result["updated"], result["unchanged"]) == (0, 1)
    assert not flow.sources.detail("admin", key)["checks"]
    assert run(flow, [])["result"]["missing"] == 1
    run(flow, [second])
    detail = flow.sources.detail("admin", key)
    current = detail["declaration"]
    assert current["snapshot"] == original["snapshot"]
    assert current["content_sha256"] == original["content_sha256"] == current["basis_sha256"]
    assert current["is_active"] and not current["review_required"]
    assert [item["kind"] for item in detail["checks"]] == ["restored", "missing"]
    second["rows"][1]["invoiceRequired"] = False
    assert run(flow, [second])["result"]["updated"] == 1
    assert flow.sources.detail("admin", key)["declaration"]["review_required"]


def test_same_version_refresh_keeps_formal_history_and_reconciles_disappearance(flow):
    raw = record()
    run(flow, [raw])
    raw["rows"][0]["sources"] = [{"packingLineId": "new-source"}]
    changed = run(flow, [raw])["result"]
    assert (changed["updated"], changed["unchanged"]) == (1, 0)
    repeated = run(flow, [raw])["result"]
    assert (repeated["updated"], repeated["unchanged"]) == (0, 1)
    disappeared = run(flow, [])["result"]
    assert (disappeared["missing"], disappeared["unchanged"]) == (1, 0)
    assert run(flow, [])["result"]["missing"] == 0
    head = flow.sources.list("admin", "", 1, 20)["items"][0]
    detail = flow.sources.detail("admin", head["id"])
    assert not head["is_active"] and head["review_required"] and head["revision"] == 1
    assert len(detail["history"]) == 1
    assert detail["history"][0]["snapshot"]["rows"][0]["sources"] is None
    assert detail["declaration"]["snapshot"]["rows"][0]["sources"][0]["packingLineId"] == "new-source"
    assert [item["kind"] for item in detail["checks"]] == ["missing", "refreshed"]


def test_switch_window_to_full_and_edit_time(flow):
    flow.plans.save("admin", LogisticsPlan(revision=0, enabled=True, lookbackDays=3))
    updated = flow.plans.save(
        "admin", LogisticsPlan(revision=1, enabled=True, times=["09:35"], lookbackDays=None)
    )
    due = datetime.fromisoformat(updated["plan"]["nextRunAt"].removesuffix("Z"))
    assert (due.hour, due.minute) == (1, 35)
    flow.plans.tick(due)
    job = flow.jobs.list("admin", 1, 20)["items"][0]
    assert job["startDate"] is job["endDate"] is None
    for invalid in (0, 367, "7"):
        with pytest.raises(ValidationError):
            LogisticsPlan(revision=2, enabled=True, lookbackDays=invalid)


def test_actual_loading_date_range_is_frozen_and_missing_is_scoped(flow):
    run(flow, [record(), record("older", loading_date="2026-12-01")])
    flow.responses.append(page([record()]))
    job = start(flow, start_date="2026-12-09", end_date="2026-12-09")
    flow.jobs.step()
    assert flow.jobs.read("admin", job["requestId"])["result"]["missing"] == 0
    assert flow.calls[-1].url.params["startDate"] == "2026-12-09"
    assert flow.calls[-1].url.params["endDate"] == "2026-12-09"
    flow.responses.append(page([]))
    next_job = start(flow, start_date="2026-12-09", end_date="2026-12-09")
    flow.jobs.step()
    assert flow.jobs.read("admin", next_job["requestId"])["result"]["missing"] == 1
    rows = flow.sources.list("admin", "", 1, 20)["items"]
    details = [flow.sources.detail("admin", item["id"])["declaration"] for item in rows]
    assert {row["snapshot"]["actualLoadingDate"]: row["is_active"] for row in details} == {
        "2026-12-09": False,
        "2026-12-01": True,
    }


def test_out_of_range_loading_date_fails_without_overwriting_sources(flow):
    run(flow, [record()])
    flow.responses.append(page([record(version="v2", loading_date="2026-12-01")]))
    job = start(flow, start_date="2026-12-09", end_date="2026-12-09")
    flow.jobs.step()
    assert flow.jobs.read("admin", job["requestId"])["phase"] == "failed"
    assert flow.sources.list("admin", "", 1, 20)["items"][0]["version_id"] == record()["versionId"]


def test_failure_after_page_does_not_change_current_sources(flow):
    run(flow, [record()])
    flow.responses.extend(
        [
            page([record(version="v2")], True, "next"),
            httpx.Response(503, json={"code": "SERVICE_UNAVAILABLE", "error": "secret-raw-body"}),
        ]
    )
    job = start(flow)
    flow.jobs.step()
    flow.jobs.step()
    outcome = flow.jobs.read("admin", job["requestId"])
    assert outcome["phase"] == "failed" and outcome["result"] is None
    assert "secret-raw-body" not in str(outcome)
    row = flow.sources.list("admin", "", 1, 20)["items"][0]
    assert row["version_id"] == record()["versionId"] and row["is_active"] and not row["review_required"]
    assert count(flow, logistics_versions) == 1


@pytest.mark.parametrize(
    "payloads",
    [
        [page([], True, None)],
        [page([], True, "")],
        [page([], False, "unexpected")],
        [page([], True, "a"), page([], True, "a")],
        [page([], True, "a"), page([], True, "b"), page([], True, "a")],
        [page([record(), record()])],
        [page([record()], True, "a"), page([record()])],
        [page([{**record(), "rows": [{**record()["rows"][0], "totalAmount": 4.01}]}])],
        [page([{**record(), "rows": [{**record()["rows"][0], "quantity": "NaN"}]}])],
        [{"data": [], "page": {"hasMore": False, "nextCursor": None}}],
    ],
)
def test_malformed_or_repeating_pages_never_replace_sources(flow, payloads):
    flow.responses.extend(deepcopy(payloads))
    job = start(flow)
    for _ in payloads:
        flow.jobs.step()
    assert flow.jobs.read("admin", job["requestId"])["phase"] == "failed"
    assert count(flow, logistics_declarations) == count(flow, logistics_versions) == 0


def test_out_of_scope_container_is_rejected(flow):
    flow.responses.append(page([record(container="CN-002")]))
    job = start(flow, "CN-001")
    flow.jobs.step()
    assert flow.jobs.read("admin", job["requestId"])["phase"] == "failed"


def test_request_idempotency_range_and_active_job_exclusion(flow):
    identifier = str(uuid4())
    first = start(flow, request_id=identifier)
    assert start(flow, request_id=identifier) == first
    with pytest.raises(ApiError, match="不能更换"):
        start(flow, "CN-001", identifier)
    with pytest.raises(ApiError, match="活动拉取"):
        start(flow)
    flow.responses.append(page([]))
    flow.jobs.step()
    assert start(flow, request_id=identifier)["phase"] == "completed"
    assert count(flow, logistics_jobs) == 1


def test_schedule_revision_beijing_time_and_no_duplicate_trigger(flow):
    body = LogisticsPlan(revision=0, enabled=True, times=["02:00"], lookbackDays=3)
    saved = flow.plans.save("admin", body)
    with pytest.raises(ApiError, match="计划已修改"):
        flow.plans.save("admin", body)
    due = datetime.fromisoformat(saved["plan"]["nextRunAt"].removesuffix("Z"))
    assert due.hour == 18  # 次日北京时间 02:00。
    flow.plans.tick(due)
    flow.plans.tick(due)
    assert count(flow, logistics_jobs) == 1
    flow.responses.append(page([]))
    flow.jobs.step()
    result = flow.jobs.list("admin", 1, 20)["items"][0]
    assert result["triggerLabel"] == "定时" and result["containerNo"] == ""
    from backend.modules.sync.policy.schedule_policy import local_today

    expected_end = local_today(due)
    expected_start = expected_end - timedelta(days=2)
    assert result["startDate"] == expected_start.isoformat()
    assert result["endDate"] == expected_end.isoformat()
    assert flow.calls[-1].url.params["startDate"] == expected_start.isoformat()


def test_revoked_admin_stops_jobs_before_external_read(flow):
    job = start(flow)

    def revoked(owner):
        raise ApiError(403, "管理员权限已撤销")

    flow.jobs.require_admin = revoked
    flow.jobs.step()
    with flow.context.engine.connect() as connection:
        outcome = (
            connection.execute(select(logistics_jobs).where(logistics_jobs.c.request_id == job["requestId"]))
            .mappings()
            .one()
        )
    assert outcome["phase"] == "failed" and not flow.calls


@pytest.mark.parametrize("status", [301, 400, 401, 503])
def test_client_errors_are_safe_and_never_follow_redirects(flow, status):
    flow.responses.append(
        httpx.Response(
            status, headers={"location": "https://evil.example"}, json={"error": "private-response"}
        )
    )
    with pytest.raises(ApiError) as error:
        flow.jobs.client.page("", 20, None)
    assert error.value.status == 502 and "private-response" not in str(error.value)
    assert len(flow.calls) == 1


def test_configuration_key_and_production_https(flow):
    flow.jobs.client.token = "short"
    assert "32" in flow.jobs.blocker()
    assert "short" not in str(flow.plans.configuration("admin"))
    with pytest.raises(ApiError):
        start(flow)
    flow.jobs.client.token = "x" * 32
    flow.jobs.client.base_url = "http://production.example"
    assert "HTTPS" in flow.jobs.blocker()
    flow.jobs.client.base_url = "http://127.0.0.1:3301"
    assert flow.jobs.blocker() is None


@pytest.mark.parametrize(
    "code,reason",
    [
        ("API_NOT_CONFIGURED", "配置至少 32 字符"),
        ("CUSTOMS_FINAL_SCHEMA_REQUIRED", "两表 SQL"),
        ("CUSTOMS_DECLARATION_SCHEMA_REQUIRED", "旧版结构错误码"),
        ("SERVICE_UNAVAILABLE", "本轮未对账"),
    ],
)
def test_upstream_503_codes_have_actionable_safe_messages(flow, code, reason):
    flow.responses.append(httpx.Response(503, json={"code": code, "error": "private-response"}))
    with pytest.raises(ApiError, match=reason) as error:
        flow.jobs.client.page("", 20, None)
    assert "private-response" not in str(error.value)


def test_loading_date_validation_extra_fields_or_duplicate_schedule_times():
    for value in [
        {"startDate": "2026-12-01"},
        {"startDate": "2026-12-10", "endDate": "2026-12-01"},
        {"startDate": "2026-02-30", "endDate": "2026-03-01"},
        {"limit": 101},
        {"limit": "20"},
    ]:
        with pytest.raises(ValidationError):
            LogisticsPull(requestId=str(uuid4()), **value)
    with pytest.raises(ValidationError):
        LogisticsPlan(revision=0, enabled=True, times=["02:00", "02:00"])


def test_real_http_authentication_and_page_permissions(flow):
    app = create_app(flow.context.settings, engine=flow.context.engine, ns=flow.context.ns)
    from fastapi.testclient import TestClient

    # 不启动生命周期，手动推进作业避免测试线程真实访问上游。
    client = TestClient(app)
    assert client.get("/api/sync/logistics/plan").status_code == 401
    login = client.post(
        "/api/session",
        json={"username": "admin", "password": "test-only-password-1234"},
        headers={"origin": flow.context.settings.origin},
    )
    assert login.status_code == 200
    assert client.get("/api/sync/logistics/plan").status_code == 200
    assert client.get("/api/source/logistics/declarations").status_code == 200
    assert (
        client.post(
            "/api/sync/logistics/jobs",
            json={"requestId": str(uuid4()), "startDate": "2026-12-01"},
            headers={"origin": flow.context.settings.origin},
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/source/logistics/declarations",
            headers={"authorization": f"Bearer {flow.context.settings.service_key}"},
        ).status_code
        == 403
    )
    app.state.logistics_jobs.client = flow.jobs.client
    flow.responses.append(page([record()]))
    submitted = client.post(
        "/api/sync/logistics/jobs",
        json={"requestId": str(uuid4()), "containerNo": "CN-001", "limit": 20},
        headers={"origin": flow.context.settings.origin},
    )
    assert submitted.status_code == 202 and submitted.json()["phase"] == "queued"
    app.state.logistics_jobs.step()
    completed = client.get(f"/api/sync/logistics/jobs/{submitted.json()['requestId']}")
    assert completed.status_code == 200 and completed.json()["phase"] == "completed"
    assert completed.headers["cache-control"] == "no-store"
    sources = client.get("/api/source/logistics/declarations").json()
    assert sources["total"] == 1
    detail = client.get(f"/api/source/logistics/declarations/{sources['items'][0]['id']}")
    assert detail.json()["declaration"]["snapshot"]["rows"][0]["totalAmount"] == "4.01"


def test_worker_reuses_persistent_job(flow):
    flow.responses.append(page([record()]))
    job = start(flow)
    LogisticsWorker(flow.plans, flow.jobs).run_once()
    assert flow.jobs.read("admin", job["requestId"])["phase"] == "completed"


def test_final_event_failure_rolls_back_corrections_new_sources_and_disappearance(flow):
    run(flow, [record(), record("d2")])

    def reject(connection, event):
        raise ApiError(409, "隔离验证订阅方失败")

    flow.jobs.events.subscribe(LogisticsSnapshotCompleted, reject)
    outcome = run(flow, [record(version="v2"), record("d3")])
    assert outcome["phase"] == "failed"
    assert count(flow, logistics_declarations) == count(flow, logistics_versions) == 2
    rows = flow.sources.list("admin", "", 1, 20)["items"]
    assert {row["external_id"] for row in rows} == {record()["declarationId"], record("d2")["declarationId"]}
    assert all(
        row["is_active"] and not row["review_required"] and row["version_id"] == record()["versionId"]
        for row in rows
    )


def test_other_environment_cannot_read_or_deactivate_existing_sources(flow):
    run(flow, [record()])
    source_id = flow.sources.list("admin", "", 1, 20)["items"][0]["id"]
    flow.context.settings.logistics_base_url = "https://another-logistics.example.test"
    client = LogisticsClient(
        flow.context.settings, httpx.MockTransport(lambda request: httpx.Response(200, json=page([])))
    )
    jobs = LogisticsJobService(flow.context.engine, client, create_events(), flow.jobs.require_admin)
    sources = LogisticsDeclarationService(flow.context.engine, jobs.scope, flow.jobs.require_admin)
    jobs.start("admin", LogisticsPull(requestId=str(uuid4())))
    jobs.step()
    assert sources.list("admin", "", 1, 20)["total"] == 0
    with pytest.raises(ApiError, match="不存在"):
        sources.detail("admin", source_id)
    assert flow.sources.detail("admin", source_id)["declaration"]["is_active"]


def test_revoked_plan_owner_disables_plan_without_enqueuing(flow):
    saved = flow.plans.save("admin", LogisticsPlan(revision=0, enabled=True, times=["02:00"]))
    due = datetime.fromisoformat(saved["plan"]["nextRunAt"].removesuffix("Z"))

    def revoked(owner):
        raise ApiError(403, "管理员权限已撤销")

    require_admin = flow.jobs.require_admin
    flow.jobs.require_admin = revoked
    flow.plans.tick(due)
    flow.jobs.require_admin = require_admin
    assert not flow.plans.configuration("admin")["plan"]["enabled"]
    assert count(flow, logistics_jobs) == 0


def test_new_migration_refuses_to_remove_saved_logistics_evidence(flow):
    from alembic import command
    from backend.manage import SCHEMA_INI, _config

    run(flow, [record()])
    config = _config(SCHEMA_INI, flow.context.engine.url.render_as_string(hide_password=False))
    with pytest.raises(RuntimeError, match="已有.*来源证据|已有业务证据"):
        command.downgrade(config, "0060_sync_lemon_accounts")
    assert count(flow, logistics_declarations) == count(flow, logistics_versions) == 1
    assert count(flow, logistics_jobs) == 1


def test_missing_check_survives_refused_downgrade(flow):
    from alembic import command
    from backend.manage import SCHEMA_INI, _config

    run(flow, [record()])
    assert run(flow, [])["result"]["missing"] == 1
    config = _config(SCHEMA_INI, flow.context.engine.url.render_as_string(hide_password=False))
    with pytest.raises(RuntimeError, match="已有物流来源复核证据"):
        command.downgrade(config, "0083_supplier_display_name")
    # 降级在 0084 被拒绝，其后的迁移已撤回；升回当前版本后核对留痕仍在。
    command.upgrade(config, "head")
    head = flow.sources.list("admin", "", 1, 20)["items"][0]
    detail = flow.sources.detail("admin", head["id"])
    assert [item["kind"] for item in detail["checks"]] == ["missing"]
    assert detail["checks"][0]["created_at"].endswith("Z")
    assert len(detail["history"]) == 1
