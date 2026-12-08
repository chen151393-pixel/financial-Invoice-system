"""合并单号搜索：数据库匹配任一编号，分页、计数和精确跳转使用同一范围。"""

import pytest
from backend.app import create_events
from backend.modules.review.dto.review_dto import DeclarationListQuery
from backend.modules.review.service.calculation_service import CalculationService
from backend.modules.review.service.review_service import ReviewService
from backend.modules.source.public import DeclarationService
from backend.tests.review_helpers import comparable_purchase as purchase
from backend.tests.review_helpers import customs_prices as customs
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import bundle, save
from backend.tests.test_source_storage import ns as ns
from pydantic import ValidationError


def test_document_search_matches_either_number_before_counts_and_paging(schema_engine, ns, monkeypatch):
    engine = schema_engine
    for index in range(3):
        identity = str(870 + index)
        declaration = customs(identity)
        if index == 2:
            declaration[1]["custrecord_swc_realno"] = "REAL%_872"
        save(ns, engine, bundle([purchase(str(200 + index), identity)], [declaration]))
    review = ReviewService(engine, DeclarationService(engine), create_events())
    CalculationService(review).rebuild()

    def forbidden(*args, **kwargs):
        raise AssertionError("合并搜索只读财务快照，不能实时查询来源")

    monkeypatch.setattr(review.declarations, "details", forbidden)

    def browse(**criteria):
        return review.browse(DeclarationListQuery(**criteria))

    for number in ("CD870", "REAL870"):
        found = browse(documentNo=number)
        assert found.total == found.counts["all"] == 1
        assert found.groups[0].recordNumber == "CD870"
    mixed = browse(documentNo="CD870，REAL871;CD870\nREAL870", pageSize=1, page=2)
    assert mixed.total == mixed.counts["all"] == mixed.pages == 2
    assert len(mixed.groups) == 1 and mixed.groups[0].recordNumber == "CD870"
    assert mixed.counts["pending"] == 2 and mixed.counts["approved"] == 0
    assert browse(documentNo="CD870", purchaseOrderNo="SUB-201").total == 0
    assert browse(documentNo="REAL870", supplierName="不存在").total == 0
    assert browse(documentNo="CD870", declarantName="不存在").total == 0
    assert browse(documentNo="REAL870", createdFrom="2026-10-01", createdTo="2026-10-31").total == 0
    assert browse(documentNo="REAL870", status="approved").total == 0
    assert browse(documentNo="SUB-201").total == 0
    assert browse(documentNo="不存在").total == 0
    for literal in ("%", "_", "%_"):
        found = browse(documentNo=literal)
        assert found.total == 1 and found.groups[0].recordNumber == "CD872"
    exact = browse(documentNo="REAL870,CD871", exactDeclarationNo="REAL870")
    assert exact.total == 1 and exact.groups[0].recordNumber == "CD870"
    assert browse(documentNo="CD870", exactDeclarationNo="REAL871").total == 0
    assert browse(documentNo="").total == browse(documentNo="，；\n ").total == 3
    # 旧接口仍按原字段过滤，不把旧调用的两个条件改成或关系。
    assert browse(recordNo="CD870").total == browse(declarationNo="REAL870").total == 1
    assert browse(recordNo="CD870", declarationNo="REAL871").total == 0


def test_document_search_reuses_bulk_input_validation():
    assert DeclarationListQuery(documentNo=" CD870，REAL871;CD870 ").documentNo == "CD870\nREAL871"
    assert DeclarationListQuery(documentNo=";".join(str(i) for i in range(50))).documentNo
    for value in ("x" * 121, ";".join(str(i) for i in range(51)), "x" * 6501):
        with pytest.raises(ValidationError):
            DeclarationListQuery(documentNo=value)
