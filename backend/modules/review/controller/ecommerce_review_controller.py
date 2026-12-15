"""电商财务核对的只读路由。"""

from typing import Annotated

from fastapi import APIRouter, Path

from backend.core.dependencies import Owner

from ..dto.ecommerce_review_dto import EcommerceReviewQuery
from ..vo.ecommerce_review_vo import EcommerceReviewDetail, EcommerceReviewPage


def create_router(service):
    router = APIRouter(prefix="/api/review/ecommerce", tags=["电商财务核对"])

    @router.post("/query", response_model=EcommerceReviewPage)
    def listing(body: EcommerceReviewQuery, owner: Owner):
        return service.listing(body)

    @router.get("/declarations/{declaration_id}", response_model=EcommerceReviewDetail)
    def detail(declaration_id: Annotated[int, Path(ge=1, le=2**64 - 1)], owner: Owner):
        return service.detail(declaration_id)

    return router
