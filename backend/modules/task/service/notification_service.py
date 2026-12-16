"""供应商开票通知：保存版本、登记人工发送；不调用企微，不以人工登记冒充渠道回执。"""

from datetime import UTC, datetime, timezone

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.write_lock import transaction

from ..dao import notification_dao, notification_delivery_dao, task_dao
from ..dao.notification_scope_dao import find_scope
from ..policy.delivery_policy import ACTIVE, BLOCK_REASON
from ..policy.notification_policy import edit_block, record_block
from .notification_batch_service import record_batch
from .notification_group_service import record_groups
from .notification_guard import require_current
from .notification_scope import MERGE_REQUIRED, current_pending
from .supplier_scope_reader import group_for_task
from .task_status_service import change_status


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class NotificationService:
    def __init__(self, engine, tasks):
        self.engine, self.tasks = engine, tasks

    def _write(self, task_id, actor, action):
        if actor.startswith("service:"):
            raise ApiError(403, "服务身份只读，不能保存或登记通知")
        try:
            with transaction(self.engine, "task") as connection:
                task = task_dao.get(connection, task_id, lock=True)
                require_current(connection, task_id)
                if task is None:
                    raise ApiError(404, "开票任务不存在")
                if notification_delivery_dao.overlapping(connection, task_id, ACTIVE):
                    raise ApiError(409, BLOCK_REASON)
                latest = notification_dao.latest(connection, task_id)
                scope = find_scope(connection, task_id, latest["id"]) if latest else None
                if scope and len(scope["members"]) > 1:
                    raise ApiError(
                        409, "该通知已按供应商合并，请从供应商合并任务保存或登记，避免只修改部分成员"
                    )
                action(connection, task, latest, _now())
        except SQLAlchemyError:
            raise ApiError(409, "通知未能保存，请刷新核实最新版本后操作") from None
        return self.tasks.detail(task_id)

    def save_draft(self, task_id, body, actor):
        def action(connection, task, latest, now):
            if task["business_line"] == "ecommerce" and len(current_pending(connection, task)) > 1:
                raise ApiError(409, MERGE_REQUIRED)
            block = edit_block(task["status"], latest["status"] if latest else None)
            if block:
                raise ApiError(409, block)
            if body.revision != (latest["version"] if latest else 0):
                raise ApiError(409, "通知已被修改，请刷新页面后核对最新内容")
            if not body.message:
                raise ApiError(400, "通知内容不能为空")
            group = group_for_task(connection, task) if task["supplier_id"] else None
            # 群名与默认群一致时记录群 ID，供以后接入企微自动发送；手填的其他群只记录名称。
            chat_id = (
                group["chat_id"]
                if group and group["enabled"] and group["group_name"] == body.groupName
                else None
            )
            notification_dao.insert_version(
                connection,
                {
                    "task_id": task["id"],
                    "version": body.revision + 1,
                    "chat_id": chat_id,
                    "recipient_name": body.groupName or None,
                    "sender_name": body.employee or None,
                    "content": body.message,
                    "created_by": actor,
                },
                now,
            )

        return self._write(task_id, actor, action)

    def record_batch(self, body, actor):
        """列表勾选批量登记线下已通知；逐个任务独立事务，规则见 notification_batch_service。"""
        return record_batch(self.engine, body, actor)

    def record_groups(self, body, actor):
        return record_groups(self.engine, body, actor)

    def record(self, task_id, body, actor):
        sent_at = body.sentAt.astimezone(UTC).replace(tzinfo=None) if body.sentAt.tzinfo else None

        def action(connection, task, latest, now):
            if latest and latest["status"] == "sent":
                # 相同登记请求的网络重试返回原结果，不产生第二条记录；其他修改一律拒绝。
                same = (
                    body.revision == latest["version"]
                    and latest["channel"] == "manual"
                    and body.confirmed
                    and sent_at == latest["sent_at"]
                    and body.note.strip() == latest["note"]
                )
                if same:
                    return
                raise ApiError(409, "已登记发送，请刷新查看原记录，不可重复登记")
            if task["business_line"] == "ecommerce" and len(current_pending(connection, task)) > 1:
                raise ApiError(409, MERGE_REQUIRED)
            block = record_block(task["status"], latest)
            if block:
                raise ApiError(409, block)
            if body.revision != latest["version"]:
                raise ApiError(409, "通知已被修改，请刷新页面后核对最新内容")
            if not body.confirmed or not body.note.strip():
                raise ApiError(400, "请确认已在企微发送并填写登记说明")
            if sent_at is None or not task["created_at"] <= sent_at <= now:
                raise ApiError(400, "发送时间须带时区，且介于任务生成时间和当前时间之间")
            notification_dao.mark_sent(
                connection,
                latest["id"],
                {"sent_by": actor, "sent_at": sent_at, "note": body.note.strip()},
                now,
            )
            change_status(connection, task, "awaiting_invoice", actor, body.note.strip(), now)

        return self._write(task_id, actor, action)
