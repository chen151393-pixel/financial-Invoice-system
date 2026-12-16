"""回写任务接口：准备、确认方案与预览、写入 NS 及结果不明时的人工核实。"""

from typing import Annotated

from backend.core.dependencies import BusinessLine, Owner, check_line
from fastapi import APIRouter, Path, Query, Request

from ..dto.task_dto import AllocationDraft, ConfirmPlan, ConfirmPreview, ResolveWrite, RevisionBody, TaskQuery

Id = Annotated[int, Path(ge=1, le=2**63 - 1)]


def session_roles(request: Request):
    return {role["code"] for role in request.state.session_user["roles"]}


def create_router(tasks, queries, executor, repairs):
    router = APIRouter(prefix="/api/writeback", tags=["NS 回写"])

    @router.get("/tasks")
    def listing(criteria: Annotated[TaskQuery, Query()], owner: Owner, line: BusinessLine):
        check_line(line, criteria.businessLine)
        return tasks.list(criteria)

    @router.get("/tasks/{task_id}")
    def detail(request: Request, task_id: Id, owner: Owner, line: BusinessLine):
        tasks.check_task_line(task_id, line)
        return tasks.get(task_id, roles=session_roles(request))

    @router.post("/tasks/{task_id}/refresh")
    def refresh(request: Request, task_id: Id, body: RevisionBody, owner: Owner, line: BusinessLine):
        tasks.check_task_line(task_id, line)
        return queries.refresh(task_id, body.revision, owner, roles=session_roles(request))

    @router.post("/tasks/{task_id}/allocation-progress")
    def allocation_progress(
        request: Request, task_id: Id, body: AllocationDraft, owner: Owner, line: BusinessLine
    ):
        tasks.check_task_line(task_id, line)
        return tasks.allocation_progress(task_id, body, owner, roles=session_roles(request))

    @router.post("/tasks/{task_id}/confirm")
    def confirm(request: Request, task_id: Id, body: ConfirmPlan, owner: Owner, line: BusinessLine):
        tasks.check_task_line(task_id, line)
        return tasks.confirm(task_id, body, owner, roles=session_roles(request))

    @router.post("/tasks/{task_id}/preview/confirm")
    def confirm_preview(task_id: Id, body: ConfirmPreview, owner: Owner, line: BusinessLine):
        tasks.check_task_line(task_id, line)
        return executor.confirm_preview(task_id, body, owner)

    @router.post("/tasks/{task_id}/execute")
    def execute(task_id: Id, body: RevisionBody, owner: Owner, line: BusinessLine):
        tasks.check_task_line(task_id, line)
        return executor.execute(task_id, body.revision, owner)

    @router.post("/tasks/{task_id}/repair")
    def repair(task_id: Id, body: RevisionBody, owner: Owner, line: BusinessLine):
        """部分写入时补写账单累计与关联发票，不新建 NS 发票记录。"""
        tasks.check_task_line(task_id, line)
        return repairs.repair(task_id, body.revision, owner)

    @router.post("/tasks/{task_id}/resolve")
    def resolve(task_id: Id, body: ResolveWrite, owner: Owner, line: BusinessLine):
        tasks.check_task_line(task_id, line)
        return executor.resolve(task_id, body, owner)

    @router.get("/invoices/{invoice_id}")
    def invoice(invoice_id: Id, owner: Owner, line: BusinessLine):
        return tasks.invoice(invoice_id, line=line)

    @router.post("/invoices/{invoice_id}/recheck")
    def recheck(invoice_id: Id, owner: Owner, line: BusinessLine):
        return tasks.recheck(invoice_id, owner, line=line)

    return router
