"""电商财务核对与整单审核。"""

from typing import Annotated

from fastapi import APIRouter, Path

from backend.core.dependencies import Owner

from ..dto.ecommerce_review_dto import EcommerceFinanceRequest, EcommerceReviewQuery
from ..vo.ecommerce_review_vo import EcommerceReviewDetail, EcommerceReviewPage


def create_router(service):
    router = APIRouter(prefix="/api/review/ecommerce", tags=["电商财务核对"])

    @router.post("/query", response_model=EcommerceReviewPage)
    def listing(body: EcommerceReviewQuery, owner: Owner):
        return service.listing(body)

    @router.get("/declarations/{declaration_id}", response_model=EcommerceReviewDetail)
    def detail(declaration_id: Annotated[int, Path(ge=1, le=2**64 - 1)], owner: Owner):
        return service.detail(declaration_id)

    @router.post("/declarations/{declaration_id}/approve", response_model=EcommerceReviewDetail)
    def approve(
        declaration_id: Annotated[int, Path(ge=1, le=2**64 - 1)], body: EcommerceFinanceRequest, owner: Owner
    ):
        return service.approve(declaration_id, body, owner)

    return router
