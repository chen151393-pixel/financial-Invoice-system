"""发票自动归档处理接口：未完成任务列表与重新归档，仅系统管理员可用。"""

from typing import Annotated

from fastapi import APIRouter, Path, Query

from backend.core.dependencies import Owner

from ..dto.invoice_archive_dto import InvoiceArchiveQuery
from ..vo.invoice_archive_vo import InvoiceArchiveList, InvoiceArchiveRow

Id = Annotated[int, Path(ge=1, le=2**63 - 1)]


def create_router(service):
    router = APIRouter(prefix="/api/matching/invoice-archives", tags=["发票自动归档"])

    @router.get("", response_model=InvoiceArchiveList)
    def archives(query: Annotated[InvoiceArchiveQuery, Query()], owner: Owner):
        return service.list(query, owner)

    @router.post("/{job_id}/retry", response_model=InvoiceArchiveRow)
    def retry(job_id: Id, owner: Owner):
        return service.retry(job_id, owner)

    return router
