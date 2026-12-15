"""供应商统一配置接口；与供应商档案复用页面授权。"""

from typing import Literal

from fastapi import APIRouter, Path

from backend.core.dependencies import BusinessLine, Owner, check_line

from ..dto.supplier_configuration_dto import ConfigurationChange, ConfigurationSave
from ..vo.supplier_configuration_vo import ConfigurationDetail, ConfigurationPreview, ConfigurationSaved


def create_router(service):
    router = APIRouter(prefix="/api/task/supplier-configurations", tags=["供应商统一维护"])

    @router.get("/{supplier_id}", response_model=ConfigurationDetail)
    def detail(
        owner: Owner,
        line: BusinessLine,
        supplier_id: int = Path(ge=1),
        businessLine: Literal["trade", "ecommerce"] = "trade",
    ):
        check_line(line, businessLine)
        return service.detail(supplier_id, businessLine, owner)

    @router.post("/preview", response_model=ConfigurationPreview)
    def preview(body: ConfigurationChange, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return service.preview(body, owner)

    @router.post("/save", response_model=ConfigurationSaved)
    def save(body: ConfigurationSave, owner: Owner, line: BusinessLine):
        check_line(line, body.businessLine)
        return service.save(body, owner)

    return router
