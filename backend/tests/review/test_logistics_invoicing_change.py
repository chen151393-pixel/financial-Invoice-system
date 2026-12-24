"""物流重新同步对电商审核与任务的影响：只有开票字段变化才重审，短暂缺失后原样返回自动恢复。"""

import copy
import json
from decimal import Decimal

import pytest
from alembic import command
from backend.core.errors import ApiError
from backend.manage import SCHEMA_INI, _config
from backend.modules.review.entity.customs_approval import customs_approvals
from backend.modules.review.entity.purchase_basis import bases
from backend.modules.source.entity.logistics_declaration import logistics_declarations, logistics_versions
from backend.modules.source.policy.logistics_invoicing_policy import invoicing_fields
from backend.modules.source.public import SourceDirectory
from backend.modules.sync.public import LogisticsDeclarationsFetched, LogisticsSnapshotCompleted
from backend.modules.task.entity import notifications, task_lines, tasks
from backend.modules.task.service import basis_guard
from backend.modules.task.service.notification_service import NotificationService
from backend.modules.task.service.task_service import TaskService
from backend.tests.review.test_ecommerce_basis import import_ticket
from backend.tests.review.test_ecommerce_correction import approve_customs
from backend.tests.review.test_ecommerce_task_recovery import (
    NUMBER,
    approve_finance,
    count,
    finance_service,
    setup_case,
)
from backend.tests.review.test_logistics_customs_match import SCOPE
from backend.tests.test_customs_receipts import _import, row
from backend.tests.test_matching import confirm_group, group
from backend.tests.test_matching import world as world
from backend.tests.test_schema_baseline import insert
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import rows
from backend.tests.test_task import USER, draft
from backend.tests.test_task import record as sent_record
from sqlalchemy import select, text, update


@pytest.fixture
def engine(schema_engine):
    return schema_engine


class Logistics:
    """按正式事件顺序重放整轮物流同步，不直接改库。"""

    def __init__(self, engine, events):
        self.engine, self.events, self.job = engine, events, 1
        with engine.begin() as connection:
            snapshot = connection.scalar(select(logistics_declarations.c.snapshot))
            # 正式同步首次入库即有版本历史，报关号更正时据此找到原号码。
            connection.execute(
                logistics_versions.insert().values(
                    declaration_id=1, revision=1, version_id="v1", is_active=True, snapshot=snapshot, job_id=1
                )
            )
        self.record = {
            **copy.deepcopy(snapshot),
            "declarationId": "ext-1",
            "versionId": "v1",
            "returnVersionId": "v1",
            "publishedAt": "2026-12-09T03:00:00Z",
        }

    def sync(self, record=None):
        self.job += 1
        with self.engine.begin() as connection:
            records = (copy.deepcopy(record),) if record else ()
            self.events.publish(connection, LogisticsDeclarationsFetched(SCOPE, self.job, records))
            self.events.publish(connection, LogisticsSnapshotCompleted(SCOPE, self.job, ""))

    def changed(self, version="v2", **values):
        """返回仅调整发布信息的新版本，可另行指定顶层字段。"""
        record = copy.deepcopy(self.record)
        record.update(versionId=version, returnVersionId=version, publishedAt="2026-12-20T03:00:00Z")
        record.update(values)
        return record


def released(engine):
    receipts, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    approve_finance(approvals, 1, USER)
    return receipts, approvals, request, Logistics(engine, approvals.events)


def state(engine):
    """任务、依据、收票和审核的完整业务状态，不含更新时间。"""
    with engine.connect() as connection:
        return {
            "tasks": connection.execute(select(tasks.c.id, tasks.c.status).order_by(tasks.c.id)).all(),
            "bases": connection.execute(select(bases.c.id, bases.c.status).order_by(bases.c.id)).all(),
            "lines": connection.execute(
                select(
                    task_lines.c.id,
                    task_lines.c.status,
                    task_lines.c.purchase_basis_id,
                    task_lines.c.requires_review,
                    task_lines.c.received_amount,
                    task_lines.c.pending_amount,
                ).order_by(task_lines.c.id)
            ).all(),
            "approvals": count(connection, customs_approvals),
            "blocked": [
                basis_guard.reason(connection, key)
                for key in connection.scalars(select(tasks.c.id).order_by(tasks.c.id))
            ],
        }


def head(engine):
    with engine.connect() as connection:
        return connection.execute(select(logistics_declarations)).mappings().one()


def test_other_fields_only_update_snapshot_and_keep_review_and_tasks(engine, world):
    _, approvals, request, logistics = released(engine)
    confirm_group(world, import_ticket(engine, world), "已核实")
    before = state(engine)
    queued = rows(engine, "SELECT id, state FROM writeback_tasks")
    assert not any(before["blocked"])

    record = logistics.changed(containerNo="NEW-1", actualLoadingDate="2026-12-01", versionNo=2)
    line = record["rows"][0]
    # 数量、金额仅补零，与原值相等
    line.update(
        hsCode="0000000000", model="新型号", grossWeight="9.9", quantity="300.0000", totalAmount="2832.90000"
    )
    for source in line["sources"]:
        source.update(skuCode="NEW-SKU", poLineId="po-9", taxIncludedAmount="1500.00")
    logistics.sync(record)

    saved = head(engine)
    assert saved["version_id"] == "v2" and saved["container_no"] == "NEW-1" and saved["snapshot"] == record
    assert (saved["basis_version_id"], saved["basis_sha256"]) == ("v1", "b" * 64)
    assert saved["revision"] == 2 and not saved["review_required"]
    assert state(engine) == before
    assert rows(engine, "SELECT id, state FROM writeback_tasks") == queued
    detail = finance_service(approvals).detail(1)
    assert detail.finance.reason == "财务审核已通过，开票任务已生成"
    # 同一版本重复提交不改写子采购或任务
    approvals.approve_batch(request, USER)
    assert state(engine) == before


def test_other_fields_between_customs_and_finance_do_not_block_release(engine):
    _, approvals, request = setup_case(engine)
    assert approvals.approve_batch(request, USER).approved
    logistics = Logistics(engine, approvals.events)
    record = logistics.changed(containerNo="NEW-1")
    record["rows"][0]["model"] = "新型号"
    logistics.sync(record)
    approve_finance(approvals, 1, USER)
    current = state(engine)
    assert len(current["tasks"]) == 2 and not any(current["blocked"])
    assert current["approvals"] == 1


def _set(path, value):
    def apply(record):
        target = record
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return apply


SOURCE = ("rows", 0, "sources", 0)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_set(("declarationNo",), "223120260005227199"), id="报关号"),
        pytest.param(_set(("customsTitle",), "另一抬头"), id="抬头"),
        pytest.param(_set((*SOURCE, "supplier"), "另一供应商"), id="供应商"),
        pytest.param(_set((*SOURCE, "purchaseOrderNo"), "PO-NEW"), id="采购单号"),
        pytest.param(_set((*SOURCE, "customOrderNo"), "PO-NEW"), id="自定义单号"),
        pytest.param(_set(("rows", 0, "declarationName"), "杠铃"), id="品名"),
        pytest.param(_set(("rows", 0, "quantity"), "301"), id="报关数量"),
        pytest.param(_set(("rows", 0, "declarationUnit"), "个"), id="报关单位"),
        pytest.param(_set(("rows", 0, "unitPrice"), "2"), id="报关单价"),
        pytest.param(_set(("rows", 0, "totalAmount"), "1"), id="报关金额"),
        pytest.param(_set(("rows", 0, "extraType"), "gift"), id="赠品"),
        pytest.param(_set(("rows", 0, "invoiceRequired"), False), id="无需开票"),
        pytest.param(_set((*SOURCE, "allocatedQuantity"), "149"), id="采购数量"),
        pytest.param(_set((*SOURCE, "unit"), "个"), id="采购单位"),
        pytest.param(_set((*SOURCE, "taxIncludedUnitPrice"), "11"), id="含税单价"),
        pytest.param(_set((*SOURCE, "taxIncludedAmount"), "1650"), id="含税金额"),
    ],
)
def test_each_invoicing_field_requires_review_again(engine, change):
    _, _, _, logistics = released(engine)
    record = logistics.changed()
    change(record)
    logistics.sync(record)
    current = state(engine)
    assert {status for _, status in current["bases"]} == {"review_required"}
    assert all(current["blocked"])
    assert head(engine)["basis_version_id"] == "v2" and head(engine)["review_required"]


@pytest.mark.parametrize("change", [{"extraType": "gift"}, {"invoiceRequired": False}])
def test_invoice_flags_block_released_tasks_even_without_new_version(engine, change):
    _, _, _, logistics = released(engine)
    logistics.sync(logistics.record)
    service = TaskService(engine, SourceDirectory(engine), invoice_files_reader=lambda *_: [])
    notes = NotificationService(engine, service)
    with engine.connect() as connection:
        sent, pending = connection.scalars(select(tasks.c.id).order_by(tasks.c.id))
    notes.save_draft(sent, draft(), USER)
    notes.record(sent, sent_record(), USER)
    with engine.connect() as connection:
        original = connection.execute(select(notifications)).one()
    before = state(engine)
    ordinary = copy.deepcopy(logistics.record)
    ordinary["rows"][0].update(extraType=None, invoiceRequired=True)
    logistics.sync(ordinary)
    assert state(engine) == before
    assert not any(before["blocked"])

    changed = copy.deepcopy(ordinary)
    changed["rows"][0].update(change)
    logistics.sync(changed)
    current = state(engine)
    assert head(engine)["review_required"]
    assert {status for _, status in current["bases"]} == {"review_required"}
    assert all(current["blocked"])
    with pytest.raises(ApiError, match="重新审核"):
        notes.save_draft(pending, draft(), USER)
    with engine.connect() as connection:
        assert connection.execute(select(notifications)).one() == original
    logistics.sync()
    logistics.sync(changed)
    assert head(engine)["review_required"] and all(state(engine)["blocked"])


@pytest.mark.parametrize("republished", [False, True], ids=["原样返回", "仅发布信息变化"])
def test_missing_then_restored_recovers_tasks_and_receipts(engine, world, republished):
    _, _, _, logistics = released(engine)
    logistics.sync(logistics.record)
    confirm_group(world, import_ticket(engine, world), "已核实")
    before = state(engine)

    logistics.sync()
    missing = state(engine)
    assert {status for _, status in missing["bases"]} == {"review_required"} and all(missing["blocked"])
    assert rows(engine, "SELECT id FROM task_lines WHERE requires_review=1 AND pending_amount=1500")
    assert head(engine)["review_required"]

    logistics.sync(logistics.changed() if republished else logistics.record)
    assert state(engine) == before
    assert not head(engine)["review_required"]
    allocation = rows(engine, "SELECT verification_status, verification_issues FROM matching_allocations")
    assert [r["verification_status"] for r in allocation] == ["valid"]
    # 发票重新进入回写队列；失效的旧队列记录留作历史
    assert [r["state"] for r in rows(engine, "SELECT state FROM writeback_tasks ORDER BY id")] == [
        "stale",
        "queued",
    ]
    # 再同步一轮不重复处理
    history = rows(engine, "SELECT verification_history FROM matching_allocations")
    logistics.sync(logistics.changed() if republished else logistics.record)
    assert state(engine) == before
    assert rows(engine, "SELECT verification_history FROM matching_allocations") == history


def test_missing_then_restored_regenerates_pending_proposal(engine, world):
    _, _, _, logistics = released(engine)
    logistics.sync(logistics.record)
    target = import_ticket(engine, world)
    original = group(world, target)
    logistics.sync()
    assert not world["queries"].invoice(target).groups
    logistics.sync(logistics.record)
    found = group(world, target)
    assert found.id != original.id and found.confirm.allowed
    confirm_group(world, target, "已核实")


def test_changed_while_missing_still_requires_review(engine):
    receipts, approvals, _, logistics = released(engine)
    logistics.sync(logistics.record)
    logistics.sync()
    record = logistics.changed()
    for source in record["rows"][0]["sources"]:
        source.update(taxIncludedUnitPrice="11", taxIncludedAmount="1650")
    logistics.sync(record)
    assert {status for _, status in state(engine)["bases"]} == {"review_required"}
    assert head(engine)["review_reason"].startswith("物流开票资料已更正")

    approve_customs(receipts, approvals)
    approve_finance(approvals, 1, USER)
    current = state(engine)
    assert [status for _, status in current["bases"]].count("active") == 2
    assert [status for _, status in current["tasks"]].count("superseded") == 2 and len(current["tasks"]) == 4


def test_receipt_correction_while_missing_is_not_restored(engine):
    receipts, _, _, logistics = released(engine)
    logistics.sync(logistics.record)
    logistics.sync()
    _import(receipts, [row(NUMBER, "01", "哑铃", "套", 301, total="2832.90")])
    logistics.sync(logistics.record)
    current = state(engine)
    assert {status for _, status in current["bases"]} == {"review_required"} and all(current["blocked"])


def test_basis_stuck_before_upgrade_recovers_on_next_sync_or_resubmit(engine):
    """升级前已卡住：来源已恢复，依据仍为待复核。"""
    _, approvals, request, logistics = released(engine)
    before = state(engine)

    def stick():
        with engine.begin() as connection:
            connection.execute(update(bases).values(status="review_required"))

    stick()
    logistics.sync(logistics.record)
    assert state(engine) == before
    stick()
    assert approvals.approve_batch(request, USER).approved
    assert state(engine) == before


def test_pending_correction_is_kept_through_disappearance(engine):
    _, _, _, logistics = released(engine)
    record = logistics.changed()
    record["rows"][0]["quantity"] = "301"
    logistics.sync(record)
    reason = head(engine)["review_reason"]
    logistics.sync()
    logistics.sync(record)
    assert head(engine)["review_required"] and head(engine)["review_reason"] == reason


def test_invoicing_fields_compare_values_not_format_or_order():
    source = {"packingLineId": "1", "supplier": "甲", "quantity": "3", "taxIncludedAmount": "0.10"}
    other = {**source, "packingLineId": "2"}
    record = {"rows": [{"sequence": "1", "quantity": "100", "sources": [source, other]}, {"sequence": "2"}]}
    same = {
        "containerNo": "x",
        "rows": [
            {"sequence": "2", "sources": []},
            {
                "sequence": "1",
                "quantity": "100.000",
                "sources": [other, {**source, "quantity": "3.0", "taxIncludedAmount": "0.1"}],
            },
        ],
    }
    assert invoicing_fields(record) == invoicing_fields(same)
    long = "1234567890123456789012345678901234567890.1"
    first, second = ({"rows": [{"sequence": "1", "quantity": value}]} for value in (long, long + "1"))
    assert invoicing_fields(first) != invoicing_fields(second)
    assert Decimal(long) != Decimal(long + "1")


def test_invoice_flags_compare_strictly_by_line_except_complete_ordinary_defaults():
    old = {"rows": [{"sequence": "1"}, {"sequence": "2"}]}
    normal = {"rows": [dict(row, extraType=None, invoiceRequired=True) for row in old["rows"]]}
    assert invoicing_fields(old) == invoicing_fields(normal)
    for flags in (
        {},
        {"invoiceRequired": True},
        {"extraType": None},
        {"extraType": "", "invoiceRequired": True},
        {"extraType": None, "invoiceRequired": 1},
        {"extraType": "gift", "invoiceRequired": True},
        {"extraType": None, "invoiceRequired": False},
    ):
        mixed = {"rows": [normal["rows"][0], {"sequence": "2", **flags}]}
        assert invoicing_fields(normal) != invoicing_fields(mixed)
        assert invoicing_fields(mixed) == invoicing_fields({"rows": mixed["rows"][::-1]})


def test_migration_starts_from_saved_version(schema_engine):
    engine = schema_engine
    config = _config(SCHEMA_INI, engine.url.render_as_string(hide_password=False))
    command.downgrade(config, "0094_review_margin_flags")
    with engine.begin() as connection:
        insert(
            connection,
            "source_logistics_declarations",
            scope_key=SCOPE,
            external_id="ext-1",
            version_id="saved-version",
            content_sha256="a" * 64,
            container_no="1836",
            declaration_no=NUMBER,
            customs_title="抬头",
            is_active=1,
            review_required=0,
            last_job_id=1,
            revision=1,
            snapshot=json.dumps({"rows": []}),
        )
    command.upgrade(config, "0095_source_logistics_basis")
    with engine.connect() as connection:
        saved = connection.execute(
            text("SELECT basis_version_id, basis_sha256 FROM source_logistics_declarations")
        ).one()
    assert tuple(saved) == ("saved-version", "a" * 64)
