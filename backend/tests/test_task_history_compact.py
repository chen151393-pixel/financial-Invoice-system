"""真实通知流程回归：精简展示，但不删除原始审计、版本或不同人员的操作。"""

from datetime import UTC, datetime

from backend.modules.task.dto.supplier_task_dto import SupplierNotificationRecord
from backend.modules.task.policy.task_history_policy import operations
from backend.tests.test_source_storage import bundle, customs, purchase, rows, save
from backend.tests.test_supplier_tasks import archive, body
from backend.tests.test_supplier_tasks import grouped as grouped
from backend.tests.test_task import USER, approve, prepare_all
from backend.tests.test_task import app_services as app_services
from backend.tests.test_task import engine as engine
from backend.tests.test_task import ns as ns


def drafts(detail):
    return [record for record in detail.history if record.label == "保存供应商合并通知"]


def test_repeated_identical_drafts_are_one_operation_but_versions_stay(grouped, app_services, engine):
    tasks, groups, notifications = grouped
    archive(app_services, tasks)
    anchor = tasks[0]["id"]
    for _ in range(5):
        notifications.save_draft(anchor, body(groups, anchor), USER)
    before = rows(engine, "SELECT * FROM task_events ORDER BY id")
    detail = groups.detail(anchor)
    assert len(drafts(detail)) == 1
    assert drafts(detail)[0].reason.startswith("CD870、CD871：")
    assert len(rows(engine, "SELECT * FROM task_notifications")) == 10
    assert rows(engine, "SELECT * FROM task_events ORDER BY id") == before
    assert [record.sequence for record in detail.history] == list(range(len(detail.history), 0, -1))
    # 原任务详情同样按实际内容去重，不只在供应商合并页处理。
    assert len(drafts(app_services["tasks"].detail(anchor))) == 1


def test_content_and_actor_changes_remain_separate(grouped, app_services):
    tasks, groups, notifications = grouped
    archive(app_services, tasks)
    anchor = tasks[0]["id"]
    notifications.save_draft(anchor, body(groups, anchor), USER)
    other_actor = "user:fs:another-person"
    notifications.save_draft(anchor, body(groups, anchor), other_actor)
    original_message = body(groups, anchor).message
    request = body(groups, anchor).model_copy(update={"message": original_message + "\n请核实抬头"})
    notifications.save_draft(anchor, request, other_actor)
    request = body(groups, anchor).model_copy(update={"message": original_message})
    notifications.save_draft(anchor, request, other_actor)
    assert len(drafts(groups.detail(anchor))) == 4  # 改后又改回，仍是两次真实编辑。


def test_same_content_with_new_member_remains_a_new_operation(grouped, app_services, engine, ns):
    tasks, groups, notifications = grouped
    archive(app_services, tasks)
    anchor = tasks[0]["id"]
    request = body(groups, anchor)
    notifications.save_draft(anchor, request, USER)
    save(ns, engine, bundle([purchase("202", "872")], [customs("872")]))
    approve(app_services, "CD872")
    for task in rows(engine, "SELECT * FROM task_tasks ORDER BY id"):
        prepare_all(app_services, task["id"])
    next_request = body(groups, anchor).model_copy(update={"message": request.message})
    detail = notifications.save_draft(anchor, next_request, USER)
    assert len(drafts(detail)) == 2
    assert drafts(detail)[0].reason.startswith("CD870、CD871、CD872：")


def test_missing_evidence_and_failure_do_not_hide_later_saves():
    at = datetime(2026, 12, 1)
    member = {"taskId": 1, "notificationId": 1}
    notice = {"id": 1, "status": "draft", "content": "同一通知"}

    def draft(identity, members):
        return {
            "id": identity,
            "task_id": 1,
            "actor": USER,
            "occurred_at": at,
            "event_type": "supplier_notice_scope",
            "details": {"members": members},
        }

    first = draft(1, [member])
    failed = {
        **first,
        "id": 2,
        "event_type": "wecom_delivery",
        "actor": "system",
        "details": {"status": "failed"},
    }
    last = draft(3, [member])
    assert [row["id"] for row in operations([first, failed, last], [notice], [])] == [1, 3]
    missing = draft(2, [{"taskId": 1, "notificationId": 99}])
    assert [row["id"] for row in operations([first, missing, last], [notice], [])] == [1, 2, 3]


def test_different_senders_and_separate_microseconds_are_not_merged():
    at = datetime(2026, 12, 1)
    base = {
        "id": 1,
        "task_id": 1,
        "actor": USER,
        "occurred_at": at,
        "event_type": "status_changed",
        "from_status": "notify_pending",
        "to_status": "awaiting_invoice",
        "reason": "已通知",
    }
    events = [
        base,
        {**base, "id": 2, "task_id": 2, "actor": "user:other"},
        {**base, "id": 3, "task_id": 2, "occurred_at": at.replace(microsecond=1)},
        {**base, "id": 4, "actor": "service:sync"},
    ]
    assert [row["id"] for row in operations(events, [], [])] == [1, 2, 3]


def test_one_merged_send_is_one_history_record_with_real_actor(grouped, app_services, engine):
    tasks, groups, notifications = grouped
    archive(app_services, tasks)
    anchor = tasks[0]["id"]
    saved = notifications.save_draft(anchor, body(groups, anchor), USER)
    sender = "user:fs:actual-sender"
    request = SupplierNotificationRecord(
        revision=saved.notification.revision,
        scopeRevision=saved.scopeRevision,
        sentAt=datetime.now(UTC),
        note="已核实并通知供应商",
        confirmed=True,
    )
    detail = notifications.record(anchor, request, sender)
    sent = [record for record in detail.history if record.label == "通知已发送，等待开票"]
    assert len(sent) == 1
    assert sent[0].actor == sent[0].actorName == sender
    assert sent[0].reason == "CD870、CD871：已核实并通知供应商"
    audit = rows(engine, "SELECT * FROM task_events WHERE to_status='awaiting_invoice'")
    assert len(audit) == 2 and all(row["actor"] == sender for row in audit)
    assert all(
        len(
            [
                record
                for record in app_services["tasks"].detail(task["id"]).history
                if record.label == "通知已发送，等待开票"
            ]
        )
        == 1
        for task in tasks
    )
