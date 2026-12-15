"""系统管理员专用的本地账号管理入口。"""

from fastapi import APIRouter, Response

from backend.core.dependencies import Owner

from ..dto.local_account_dto import CreateLocalAccount, ResetLocalPassword
from ..vo.local_account_vo import TemporaryCredential


def create_router(service):
    router = APIRouter(prefix="/api/identity/local-accounts", tags=["本地账号"])

    @router.post("", status_code=201, response_model=TemporaryCredential)
    def create(body: CreateLocalAccount, owner: Owner, response: Response):
        response.headers["Cache-Control"] = "no-store"
        return service.create(body, owner)

    @router.post("/{user_id}/reset-password", response_model=TemporaryCredential)
    def reset(user_id: int, body: ResetLocalPassword, owner: Owner, response: Response):
        response.headers["Cache-Control"] = "no-store"
        return service.reset(user_id, body.revision, owner)

    return router
