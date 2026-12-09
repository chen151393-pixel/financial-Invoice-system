"""人员业务分工：沿用人员与权限管理授权。"""

from fastapi import APIRouter, Path

from backend.core.dependencies import Owner

from ..dto.user_business_dto import UserBusinessSave
from ..vo.user_business_vo import UserBusinessDetail


def create_router(service):
    router = APIRouter(prefix="/api/identity/users", tags=["人员业务分工"])

    @router.get("/{user_id}/business", response_model=UserBusinessDetail)
    def detail(owner: Owner, user_id: int = Path(ge=1)):
        return service.detail(user_id, owner)

    @router.put("/{user_id}/business", response_model=UserBusinessDetail)
    def save(body: UserBusinessSave, owner: Owner, user_id: int = Path(ge=1)):
        return service.save(user_id, body, owner)

    return router
