"""物流计划、手动后台拉取和独立执行历史；只读上游，不接受服务身份写入。"""

from fastapi import APIRouter, Path, Query

from backend.core.dependencies import Owner

from ..dto.logistics_dto import LogisticsCutoverConfirmation, LogisticsPlan, LogisticsPull
from ..dto.ns_run_dto import UUID


def create_router(jobs, plans):
    router = APIRouter(prefix="/api/sync/logistics", tags=["物流同步"])

    @router.get("/plan")
    def configuration(owner: Owner):
        return plans.configuration(owner)

    @router.put("/plan")
    def save(body: LogisticsPlan, owner: Owner):
        return plans.save(owner, body)

    @router.post("/cutover/confirm")
    def confirm_cutover(body: LogisticsCutoverConfirmation, owner: Owner):
        return jobs.cutover.confirm(owner, body)

    @router.post("/jobs", status_code=202)
    def start(body: LogisticsPull, owner: Owner):
        return jobs.start(owner, body)

    @router.get("/jobs")
    def listing(owner: Owner, page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100)):
        return jobs.list(owner, page, pageSize)

    @router.get("/jobs/{request_id}")
    def detail(owner: Owner, request_id: str = Path(pattern=UUID)):
        return jobs.read(owner, request_id)

    return router
