"""核对海关审核真实生成的电商子采购，覆盖来源映射、留档与查询范围。"""

import pytest
from backend.core.errors import ApiError
from backend.modules.review.dto.ecommerce_review_dto import EcommerceReviewQuery
from backend.modules.review.service.ecommerce_review_service import EcommerceReviewService
from backend.modules.source.entity import logistics_declarations, purchase_order_lines
from backend.tests.review.test_ecommerce_task_recovery import setup_case
from backend.tests.review.test_logistics_customs_match import SCOPE, insert_source
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import select, update


def test_read_generated_purchases_and_pending_declarations(schema_engine):
    reader = EcommerceReviewService(schema_engine, SCOPE)
    _, approvals, request = setup_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    with schema_engine.begin() as connection:
        insert_source(connection, 2, declaration_no="223120260005227145")
        insert_source(connection, 3, scope="other-environment", declaration_no="223120260005227146")
        insert_source(connection, 4, declaration_no="223120260005227147")
        connection.execute(
            update(logistics_declarations).where(logistics_declarations.c.id == 4).values(is_active=False)
        )
        source = connection.scalar(
            select(logistics_declarations.c.snapshot).where(logistics_declarations.c.id == 1)
        )
        connection.execute(
            update(logistics_declarations)
            .where(logistics_declarations.c.id == 1)
            .values(snapshot={**source, "actualLoadingDate": "2026-12-14"})
        )

    page = reader.listing(EcommerceReviewQuery(documentNo="1836"))
    assert page.counts.model_dump() == {"all": 2, "generated": 1, "pending": 1}
    assert [(row.id, row.orderCount, row.purchaseLineCount) for row in page.items] == [
        ("2", 0, 0),
        ("1", 2, 2),
    ]
    ready = reader.listing(EcommerceReviewQuery(status="generated", supplierName="电商供应商1", page=100))
    assert ready.page == 1 and [row.id for row in ready.items] == ["1"]
    assert reader.listing(EcommerceReviewQuery(startDate="2026-12-14")).total == 1
    assert reader.listing(EcommerceReviewQuery(purchaseOrderNo="EC-1-")).total == 1
    assert reader.listing(EcommerceReviewQuery(status="pending")).items[0].id == "2"

    detail = reader.detail(1)
    (declaration,) = detail.lines
    assert (declaration.lineNo, declaration.quantity, declaration.amount, declaration.currency) == (
        "1",
        "300",
        "2832.9",
        "USD",
    )
    assert [
        (line.packingLineId, line.quantity, line.amount, line.currency) for line in declaration.purchases
    ] == [
        ("pack-1", "150", "1500", "CNY"),
        ("pack-2", "150", "1500", "CNY"),
    ]
    assert not detail.unlinked and not detail.notice
    assert not reader.detail(2).lines[0].purchases
    for hidden in (3, 4, 99):
        with pytest.raises(ApiError) as err:
            reader.detail(hidden)
        assert err.value.status == 404


def test_unknown_packing_line_and_changed_version_are_not_paired(schema_engine):
    _, approvals, request = setup_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    reader = EcommerceReviewService(schema_engine, SCOPE)
    with schema_engine.begin() as connection:
        connection.execute(
            update(purchase_order_lines)
            .where(purchase_order_lines.c.source_line_key == "pack-2")
            .values(source_line_key="another-packing-line")
        )
    detail = reader.detail(1)
    assert [row.packingLineId for row in detail.lines[0].purchases] == ["pack-1"]
    assert [row.packingLineId for row in detail.unlinked] == ["another-packing-line"]
    with schema_engine.begin() as connection:
        connection.execute(update(logistics_declarations).values(content_sha256="c" * 64))
    detail = reader.detail(1)
    assert len(detail.unlinked) == 2 and not detail.lines[0].purchases
    assert "当前报关版本缺少有效海关审核" in detail.notice
