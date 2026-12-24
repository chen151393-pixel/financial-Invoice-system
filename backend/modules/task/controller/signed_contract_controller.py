"""回签合同接口：批量上传，按文件名识别子采购单并归档到所属报关单文件夹。"""

from fastapi import APIRouter

from backend.core.dependencies import BusinessLine, Owner

from ..dto.signed_contract_dto import SignedContractRevoke, SignedContractUpload
from ..vo.signed_contract_vo import SignedRevokeResult, SignedUploadResult
from .task_controller import Id, TaskId


def create_router(service, revocations):
    router = APIRouter(prefix="/api/tasks", tags=["回签合同"])

    @router.post("/signed-contracts/upload", response_model=SignedUploadResult)
    def upload(body: SignedContractUpload, owner: Owner, line: BusinessLine):
        return service.upload(body, owner, line=line)

    @router.post("/{task_id}/signed-contracts/{order_id}/revoke", response_model=SignedRevokeResult)
    def revoke(task_id: TaskId, order_id: Id, body: SignedContractRevoke, owner: Owner, line: BusinessLine):
        return revocations.revoke(task_id, order_id, body, owner, line=line)

    return router
