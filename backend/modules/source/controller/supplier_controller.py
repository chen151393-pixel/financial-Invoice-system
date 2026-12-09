"""电商供应商手工主档接口，页面访问由统一身份依赖保护。"""

from fastapi import APIRouter

from backend.core.dependencies import Owner

from ..dto.supplier_dto import SupplierSave
from ..vo.supplier_vo import SupplierSaved


def create_router(service):
    router = APIRouter(prefix="/api/source/suppliers", tags=["供应商主档"])

    @router.post("/ecommerce/save", response_model=SupplierSaved)
    def save(body: SupplierSave, owner: Owner):
        return service.save(body, owner)

    return router
