"""发票文件接口：批量上传，按发票号码找到比对通过的子采购单并归档到所属报关单文件夹。"""

from fastapi import APIRouter

from backend.core.dependencies import BusinessLine, CurrentUser, Owner
from backend.core.errors import ApiError

from ..dto.invoice_file_dto import InvoiceFileUpload
from ..vo.invoice_file_vo import InvoiceFileResult

# 每批最多 20 个 10 MB 文件；预留 Base64 膨胀和 JSON 元数据空间。
# 仅该上传地址使用大请求边界，其他业务接口仍沿用默认限制。
JSON_BODY_LIMITS = {r"/api/matching/invoice-files/upload": 280 * 1024 * 1024}


def create_router(service):
    router = APIRouter(prefix="/api/matching/invoice-files", tags=["发票文件"])

    @router.post("/upload", response_model=InvoiceFileResult)
    def upload(body: InvoiceFileUpload, owner: Owner, line: BusinessLine, user: CurrentUser):
        if body.taskScope is None and not user["canUseInvoicePool"]:
            raise ApiError(403, "采购人员仅可在开票任务详情中上传本任务的发票文件")
        return service.upload(body, owner, line=line)

    return router
