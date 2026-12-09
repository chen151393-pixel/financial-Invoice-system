"""物流来源及版本只读查询，仅同步管理员使用。"""

from fastapi import APIRouter, Path, Query

from backend.core.dependencies import Owner


def create_router(service):
    router = APIRouter(prefix="/api/source/logistics/declarations", tags=["物流来源"])

    @router.get("")
    def listing(
        owner: Owner,
        containerNo: str = Query("", max_length=190),
        page: int = Query(1, ge=1),
        pageSize: int = Query(20, ge=1, le=100),
    ):
        return service.list(owner, containerNo.strip(), page, pageSize)

    @router.get("/{head_id}")
    def detail(owner: Owner, head_id: int = Path(ge=1)):
        return service.detail(owner, head_id)

    return router
