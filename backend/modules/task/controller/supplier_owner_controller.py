"""供应商人员关联接口；页面授权由统一身份依赖校验。"""

from typing import Literal

from fastapi import APIRouter, Path, Query

from backend.core.dependencies import BusinessLine, Owner, check_line

from ..dto.supplier_owner_dto import OwnerChange, OwnerQuery, OwnerSave
from ..vo.supplier_owner_vo import (
    OwnerHistory,
    OwnerImpact,
    OwnerList,
    OwnerMemberOptions,
    OwnerOptions,
    OwnerSaved,
)


def create_router(service):
    router = APIRouter(prefix="/api/task/supplier-owners", tags=["供应商人员关联"])

    @router.get("/options", response_model=OwnerOptions)
    def options(owner: Owner, line: BusinessLine, businessLine: Literal["trade", "ecommerce"] = "trade"):
        check_line(line, businessLine)
        return service.options(businessLine)

    @router.get("/members", response_model=OwnerMemberOptions)
    def members(
        owner: Owner,
        line: BusinessLine,
        query: str = Query(default="", max_length=100),
        businessLine: Literal["trade", "ecommerce"] = "trade",
    ):
        check_line(line, businessLine)
        return service.members(query, businessLine)

    @router.post("/query", response_model=OwnerList)
    def query(body: OwnerQuery, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return service.browse(body)

    @router.get("/{supplier_id}/history", response_model=OwnerHistory)
    def history(
        owner: Owner,
        line: BusinessLine,
        supplier_id: int = Path(ge=1),
        businessLine: Literal["trade", "ecommerce"] = "trade",
    ):
        check_line(line, businessLine)
        return service.history(supplier_id, businessLine)

    @router.post("/preview", response_model=OwnerImpact)
    def preview(body: OwnerChange, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return service.preview(body, owner)

    @router.post("/save", response_model=OwnerSaved)
    def save(body: OwnerSave, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return service.save(body, owner)

    return router
