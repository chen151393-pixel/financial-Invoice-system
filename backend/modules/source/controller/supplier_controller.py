"""外贸与电商供应商手工主档接口，页面访问由统一身份依赖保护。"""

from typing import Literal

from fastapi import APIRouter

from backend.core.dependencies import BusinessLine, Owner, check_line

from ..dto.supplier_dto import SupplierSave
from ..vo.supplier_vo import SupplierSaved


def create_router(service):
    router = APIRouter(prefix="/api/source/suppliers", tags=["供应商主档"])

    @router.post("/{business_line}/save", response_model=SupplierSaved)
    def save(
        business_line: Literal["trade", "ecommerce"], body: SupplierSave, owner: Owner, line: BusinessLine
    ):
        check_line(line, business_line)
        return service.save(body, owner, business_line)

    return router
