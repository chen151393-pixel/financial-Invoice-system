"""采购合同印章维护接口。"""

from fastapi import APIRouter, Query, Response

from backend.core.dependencies import Owner

from ..dto.contract_stamp_dto import SaveContractStamp
from ..vo.contract_stamp_vo import ContractStamp, ContractStampList

PREFIX = "/api/source/contract-stamps"
JSON_BODY_LIMITS = {PREFIX: 3 * 1024 * 1024}


def create_router(service):
    router = APIRouter(prefix=PREFIX, tags=["采购合同印章"])

    @router.get("", response_model=ContractStampList)
    def listing(owner: Owner):
        return service.browse(owner)

    @router.post("", response_model=ContractStamp)
    def save(body: SaveContractStamp, owner: Owner):
        return service.save(body, owner)

    @router.get("/image")
    def image(owner: Owner, title: str = Query(min_length=1, max_length=500)):
        return Response(
            content=service.preview(title, owner),
            media_type="image/png",
            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
        )

    return router
