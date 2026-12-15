"""开票跟进接口：任务列表、详情、保存合同、报关资料单项重试、通知草稿与人工发送登记（单个、批量）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request

from backend.core.dependencies import BusinessLine, Owner

from ..dto.notification_dto import NotificationBatchRecord, NotificationDraft, NotificationRecord
from ..dto.notification_group_dto import NotificationGroupBatchRecord
from ..dto.task_dto import ClosureRequest, TaskListQuery
from ..vo.notification_vo import NotificationBatchResult, NotificationGroupBatchResult
from ..vo.task_vo import TaskDetail, TaskList

Id = Annotated[int, Path(ge=1, le=2**63 - 1)]
DocType = Annotated[str, Path(pattern=r"^(customs_declaration|sales_contract|invoice)$")]


def checked_task(request: Request, task_id: Id, line: BusinessLine) -> int:
    request.app.state.task_access([task_id], line)
    return task_id


TaskId = Annotated[int, Depends(checked_task)]


def create_router(tasks, documents, notifications, closures, declarations):
    router = APIRouter(prefix="/api/tasks", tags=["开票跟进"])

    @router.post("/query", response_model=TaskList)
    def query(body: TaskListQuery, line: BusinessLine):
        return tasks.browse(body, business_line=line)

    @router.post("/notification/record-batch", response_model=NotificationBatchResult)
    def record_notifications(body: NotificationBatchRecord, owner: Owner, line: BusinessLine):
        tasks.require_line(body.taskIds, line)
        return notifications.record_batch(body, owner)

    @router.post("/notification/record-groups", response_model=NotificationGroupBatchResult)
    def record_notification_groups(body: NotificationGroupBatchRecord, owner: Owner, line: BusinessLine):
        tasks.require_line([value for group in body.groups for value in [group.id, *group.memberIds]], line)
        return notifications.record_groups(body, owner)

    @router.get("/{task_id}", response_model=TaskDetail)
    def detail(task_id: TaskId, owner: Owner):
        return tasks.detail(task_id)

    @router.post("/{task_id}/documents/{order_id}/prepare", response_model=TaskDetail)
    def prepare(task_id: TaskId, order_id: Id, owner: Owner):
        return documents.prepare(task_id, order_id, owner)

    @router.post("/{task_id}/declaration-documents/{doc_type}/prepare", response_model=TaskDetail)
    def prepare_declaration(task_id: TaskId, doc_type: DocType, owner: Owner):
        return declarations.retry(task_id, doc_type, owner)

    @router.post("/{task_id}/notification/draft", response_model=TaskDetail)
    def save_notification(task_id: TaskId, body: NotificationDraft, owner: Owner):
        return notifications.save_draft(task_id, body, owner)

    @router.post("/{task_id}/notification/record", response_model=TaskDetail)
    def record_notification(task_id: TaskId, body: NotificationRecord, owner: Owner):
        return notifications.record(task_id, body, owner)

    @router.post("/{task_id}/lines/{line_id}/close", response_model=TaskDetail)
    def close(task_id: TaskId, line_id: Id, body: ClosureRequest, owner: Owner):
        return closures.close(task_id, line_id, body, owner)

    return router
