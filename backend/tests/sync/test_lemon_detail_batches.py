"""模拟同日大量明细、读取超时和断点恢复，使用隔离数据库。"""

from datetime import datetime
from uuid import uuid4

import httpx
import pytest
from backend.core.errors import ApiError
from backend.integrations.lemon.invoice_details import LemonInvoiceDetails
from backend.modules.invoice.entity import headers, versions
from backend.modules.sync.dao import lemon_plan_dao
from backend.modules.sync.dto.lemon_batch_dto import RetryBatch
from backend.modules.sync.dto.lemon_invoice_dto import PullLemonInvoices
from backend.modules.sync.policy.lemon_detail_batches import detail_groups, scoped_records
from backend.modules.sync.service.lemon_worker import LemonWorker
from backend.tests.sync.lemon_detail_fixtures import full_invoice
from backend.tests.sync.test_lemon_account_services import adapter, reply
from backend.tests.sync.test_lemon_background import drain, plan, request
from backend.tests.sync.test_lemon_background import world as world
from backend.tests.sync.test_lemon_invoices import OWNER, body, count


def invoices(size):
    return [full_invoice(InvoiceId=i, Number=f"{i:020d}") for i in range(1, size + 1)]


def submit(world):
    batch = request(accountMode="selected", accountIds=["7"])
    world.batches.submit(OWNER, batch)
    return batch.requestId


def test_split_by_selected_count_keeps_whole_days_and_all_exclusions():
    rows = invoices(241)
    for i, row in enumerate(rows):
        row["InvoiceDateText"] = f"2026-10-{i // 30 + 1:02}"
    ids = set(range(1, 121))
    groups = detail_groups(rows[::-1], ids)
    assert [sum(r["InvoiceId"] in ids for r in group) for group in groups] == [30] * 4
    assert [r for group in groups for r in group] == rows
    assert detail_groups(rows, set(range(1, 41))) == [rows]


def test_schedule_reads_only_planned_dates_and_counts_each_invoice_once(world):
    # 复现 241 张票头、120 张需明细，含同一天大量发票和范围外类型。
    rows = invoices(241)
    for i, row in enumerate(rows):
        day = min(i // 30 + 1, 5)
        row["InvoiceDateText"] = f"2026-10-{day:02}"
        row["Detail"]["invoiceDate"] = row["InvoiceDateText"] + "T00:00:00"
        if i >= 120:
            row["BusinessTypeText"] = "办公费"
            del row["Detail"]
    calls = []

    def read(token, asid, start, end):
        return [row for row in rows if start <= row["InvoiceDateText"] <= end]

    def enrich(token, asid, records, selected_ids, *, professional):
        assert not professional and len(selected_ids) <= 40
        calls.extend(selected_ids)
        return records

    world.upstream.invoices = read
    world.upstream.invoice_details = enrich
    world.plans.save(OWNER, plan(lookbackDays=20, accountMode="selected", accountIds=["7"]))
    now = datetime(2026, 10, 20)
    with world.engine.begin() as connection:
        lemon_plan_dao.save(connection, world.worker.scope, {"next_run_at": now})
    world.plans.tick(OWNER, now)
    result = drain(world, world.batches.list(OWNER)["items"][0]["requestId"])
    assert result["phase"] == "completed" and result["fetched"] == 241 and result["created"] == 120
    assert result["accounts"][0]["counts"]["excluded"] == 121
    assert result["accounts"][0]["total"] == 4
    assert sorted(calls) == list(range(1, 121))


def test_duplicate_invoice_across_groups_rejected_before_save(world):
    rows = invoices(41)
    rows[-1]["Number"] = rows[0]["Number"]
    world.upstream.rows = rows
    result = drain(world, submit(world))
    assert result["phase"] == "failed" and result["created"] == 0
    assert "重复票号" in result["accounts"][0]["windows"][0]["error"]


def test_professional_same_day_restart_and_retry_only_failed_ids(world):
    rows = invoices(81)
    rows.append(full_invoice(InvoiceId=82, Number="82", BusinessTypeText="办公费"))
    world.upstream.allowed = []
    world.upstream.professional_accounts = lambda token: [
        {"asid": "7", "name": "测试账套", "edition": "professional"}
    ]
    world.upstream.professional_invoices = lambda *args: rows
    calls = []

    def read(token, asid, records, selected_ids, *, professional):
        assert professional and len(selected_ids) <= 40
        calls.append(selected_ids)
        if len(calls) == 2:
            raise ApiError(502, "明细返回格式异常")
        return records

    world.upstream.invoice_details = read
    request_id = submit(world)
    world.worker.run_once()
    world.worker.run_once()
    assert not calls
    rows.reverse()
    world.worker = LemonWorker(world.plans, world.jobs)
    partial = drain(world, request_id)
    assert partial["phase"] == "partial" and partial["failed"] == 1
    assert partial["created"] == 41 and partial["fetched"] == 42
    assert partial["accounts"][0]["counts"]["excluded"] == 1
    assert [len(c) for c in calls] == [40, 40, 1]
    assert set.union(*calls) == set(range(1, 82))
    retry = RetryBatch(requestId=str(uuid4()))
    world.batches.retry(OWNER, request_id, retry)
    completed = drain(world, retry.requestId)
    assert completed["phase"] == "completed" and completed["created"] == 40
    assert len(calls) == 4 and calls[-1] == calls[1]
    assert count(world.engine, headers) == count(world.engine, versions) == 81
    assert "detailScope" not in str(world.accounts.configuration(OWNER)["latest"])


def test_timeout_subdivides_only_uncommitted_rows_and_stops(world):
    world.upstream.rows = invoices(8)
    attempts = []

    def read(token, asid, records, selected_ids, *, professional):
        assert not professional
        attempts.append(selected_ids)
        if 1 in selected_ids:
            raise ApiError(502, "明细读取超时", code="lemon_detail_timeout")
        return records

    world.upstream.invoice_details = read
    result = drain(world, submit(world))
    assert [len(ids) for ids in attempts] == [8, 4, 4, 2, 2]
    assert result["phase"] == "partial" and result["failed"] == 1
    assert result["fetched"] == result["created"] == count(world.engine, headers) == 6
    assert result["accounts"][0]["total"] == 3


def test_scope_missing_or_changed_edition_is_rejected():
    scope = {"sourceIds": [1, 2], "professional": True}
    with pytest.raises(ApiError, match="未能找齐"):
        scoped_records(invoices(1), scope, True)
    with pytest.raises(ApiError, match="版本已变化"):
        scoped_records(invoices(2), scope, False)


def test_immediate_pull_batches_reads_but_commits_once(world):
    world.upstream.rows = invoices(41)
    calls = []

    def read(token, asid, records, selected_ids, *, professional):
        calls.append(len(selected_ids))
        if len(calls) == 2:
            raise ApiError(502, "第二组失败")
        return records

    world.upstream.invoice_details = read
    with pytest.raises(ApiError, match="第二组失败"):
        world.invoices.pull(OWNER, PullLemonInvoices(**body()))
    assert calls == [40, 1] and count(world.engine, headers) == 0


@pytest.mark.parametrize("persistent", [False, True])
def test_timeout_retries_only_current_invoice_once(persistent):
    rows = invoices(2)
    calls = []

    def handler(request):
        if request.url.path != "/api/Invoice":
            return reply(request)
        key = int(request.url.params["invoiceId"])
        calls.append(key)
        if key == 2 and (persistent or len(calls) == 2):
            raise httpx.ReadTimeout("private", request=request)
        return httpx.Response(200, json={"state": 1000, "data": {"invoiceData": rows[key - 1]["Detail"]}})

    client = LemonInvoiceDetails(adapter(handler))
    if persistent:
        with pytest.raises(ApiError) as caught:
            client.enrich("private-user-token", "21", rows, {1, 2})
        assert caught.value.code == "lemon_detail_timeout"
    else:
        assert client.enrich("private-user-token", "21", rows, {1, 2}) == rows
    assert calls == [1, 2, 2]
