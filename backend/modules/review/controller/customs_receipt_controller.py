"""海关回执接口：导入、列表与重新匹配。比对规则与可操作判断在后端。"""

from fastapi import APIRouter, Query

from backend.core.dependencies import BusinessLine, Owner, check_line

from ..dto.customs_receipt_dto import (
    CustomsApproveRequest,
    CustomsImportRequest,
    CustomsReceiptQuery,
    CustomsRematchRequest,
)
from ..vo.customs_import_vo import CustomsImportJob, CustomsImportJobs, CustomsTitles
from ..vo.customs_receipt_vo import (
    CustomsApproveResult,
    CustomsImportHistory,
    CustomsReceiptList,
    RematchResult,
)


def create_router(service, approval, imports=None):
    router = APIRouter(prefix="/api/review/customs-receipts", tags=["海关比对"])

    @router.get("/titles", response_model=CustomsTitles)
    def titles(line: BusinessLine, search: str = Query("", max_length=120)):
        return service.titles(search, business_line=line)

    @router.get("/import-history", response_model=CustomsImportHistory)
    def import_history(
        owner: Owner,
        page: int = Query(1, ge=1),
        pageSize: int = Query(5, ge=1, le=20),
    ):
        return service.import_history(page, pageSize)

    @router.post("/approve-batch", response_model=CustomsApproveResult)
    def approve_batch(body: CustomsApproveRequest, owner: Owner, line: BusinessLine):
        return approval.approve_batch(body, owner, business_line=line)

    @router.post("/import", response_model=CustomsImportJob, status_code=202)
    def import_file(body: CustomsImportRequest, owner: Owner, line: BusinessLine):
        return imports.enqueue(body, owner, business_line=line)

    @router.get("/imports", response_model=CustomsImportJobs)
    def import_jobs(owner: Owner):
        return imports.browse(owner)

    @router.post("/query", response_model=CustomsReceiptList)
    def query(body: CustomsReceiptQuery, line: BusinessLine):
        check_line(line, body.businessLine)
        return service.browse(body)

    @router.post("/rematch", response_model=RematchResult)
    def rematch(body: CustomsRematchRequest, owner: Owner):
        return service.rematch(body, owner)

    return router
