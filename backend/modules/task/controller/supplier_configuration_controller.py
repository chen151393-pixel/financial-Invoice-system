"""供应商统一配置接口；与供应商档案复用页面授权。"""

from typing import Literal

from fastapi import APIRouter, Path, Query

from backend.core.dependencies import Owner

from ..dto.supplier_configuration_dto import ConfigurationChange, ConfigurationSave
from ..vo.supplier_configuration_vo import ConfigurationDetail, ConfigurationPreview, ConfigurationSaved


def create_router(service):
    router = APIRouter(prefix="/api/task/supplier-configurations", tags=["供应商统一维护"])

    @router.get("/{supplier_id}", response_model=ConfigurationDetail)
    def detail(
        owner: Owner, supplier_id: int = Path(ge=1), businessLine: Literal["trade", "ecommerce"] = "trade",
        companyId: int | None = Query(default=None, ge=1),
    ):
        return service.detail(supplier_id, businessLine, owner, companyId)

    @router.post("/preview", response_model=ConfigurationPreview)
    def preview(body: ConfigurationChange, owner: Owner):
        return service.preview(body, owner)

    @router.post("/save", response_model=ConfigurationSaved)
    def save(body: ConfigurationSave, owner: Owner):
        return service.save(body, owner)

    return router
