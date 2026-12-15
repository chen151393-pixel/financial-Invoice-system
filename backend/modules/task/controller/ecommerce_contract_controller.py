"""电商开票任务的合同预览、单份 Excel 及整组 ZIP。"""

from urllib.parse import quote

from fastapi import APIRouter, Response

from backend.core.dependencies import Owner

from ..dto.ecommerce_contract_dto import ContractDownload, ContractScope
from ..vo.ecommerce_contract_vo import ContractPreview
from .task_controller import Id, TaskId

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _file(result, media_type):
    filename, content = result
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename, safe=""),
            "Cache-Control": "no-store",
        },
    )


def create_router(service):
    router = APIRouter(prefix="/api/task/{task_id}/contracts", tags=["电商子采购合同"])

    @router.post("/{order_id}/preview", response_model=ContractPreview)
    def preview(task_id: TaskId, order_id: Id, body: ContractScope, owner: Owner, response: Response):
        response.headers["Cache-Control"] = "no-store"
        return service.preview(task_id, order_id, body)

    @router.post("/{order_id}/download", response_class=Response)
    def download(task_id: TaskId, order_id: Id, body: ContractDownload, owner: Owner):
        return _file(service.download(task_id, order_id, body), XLSX)

    @router.post("/archive", response_class=Response)
    def archive(task_id: TaskId, body: ContractScope, owner: Owner):
        return _file(service.archive(task_id, body), "application/zip")

    return router
