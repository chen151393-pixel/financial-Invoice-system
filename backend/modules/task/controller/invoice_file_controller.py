"""任务详情中的进项发票原件查看。"""

from urllib.parse import quote

from fastapi import APIRouter, Response

from backend.core.dependencies import Owner

from .task_controller import Id, TaskId


def create_router(service):
    router = APIRouter(prefix="/api/task/{task_id}/invoice-files", tags=["任务发票文件"])

    @router.post("/{file_id}/content", response_class=Response)
    def content(task_id: TaskId, file_id: Id, owner: Owner):
        filename, media_type, data = service.read(task_id, file_id)
        return Response(
            data,
            media_type=media_type,
            headers={"Content-Disposition": "inline; filename*=UTF-8''" + quote(filename, safe="")},
        )

    return router
