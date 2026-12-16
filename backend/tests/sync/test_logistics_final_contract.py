"""两表最终版本契约、旧身份隔离和人工切换审核的针对性回归。"""

from copy import deepcopy
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from backend.core.errors import ApiError
from backend.integrations.logistics.contract import FINAL_PROTOCOL, LEGACY_PROTOCOL
from backend.modules.source.entity.logistics_declaration import logistics_declarations, logistics_versions
from backend.modules.source.entity.logistics_declaration_source import logistics_declaration_sources
from backend.modules.source.public import (
    customs_origins_by_number,
    logistics_declaration_sources_by_ids,
)
from backend.modules.source.service.logistics_declaration_service import on_logistics_declarations_fetched
from backend.modules.sync.dao import logistics_plan_dao
from backend.modules.sync.dto.logistics_dto import LogisticsCutoverConfirmation, LogisticsPlan
from backend.modules.sync.dto.logistics_response_dto import LogisticsDeclaration
from backend.modules.sync.entity.logistics_job import logistics_jobs, logistics_pages
from backend.tests.sync.test_logistics_sync import count, page, record, run, start
from backend.tests.sync.test_logistics_sync import flow as flow
from pydantic import ValidationError
from sqlalchemy import select, update


def legacy(flow, identity="old-source", job_id=90001):
    raw = record()
    raw["declarationId"] = identity
    raw["returnVersionId"] = "old-return-version"
    raw["importedAt"] = "2026-12-01T01:00:00Z"
    for key in ("versionId", "versionNo", "confirmedAt", "publishedAt"):
        raw.pop(key)
    with flow.context.engine.begin() as connection:
        on_logistics_declarations_fetched(
            connection,
            SimpleNamespace(scope=flow.jobs.scope, job_id=job_id, records=(raw,), protocol=LEGACY_PROTOCOL),
        )
    return raw


def test_document_sample_nullable_times_precision_auxiliary_fields_are_preserved():
    raw = record()
    raw["rows"][0].update(
        quantity="3.0000000000",
        unitPrice="1.3330000000",
        totalAmount="4.0100000000",
        taxMode="照章征税",
        originCountry=None,
    )
    raw["header"]["grossWeight"] = "12.3400000000"
    raw["confirmedAt"] = "2026-12-09T10:00:00.000+08:00"
    parsed = LogisticsDeclaration.model_validate(raw).model_dump()
    assert parsed["importedAt"] is None and parsed["priceEditedAt"] is None
    assert parsed["confirmedAt"] == raw["confirmedAt"] and parsed["publishedAt"] == raw["publishedAt"]
    assert parsed["rows"][0]["totalAmount"] == "4.0100000000"
    assert parsed["rows"][0]["taxMode"] == "照章征税"
    assert parsed["rows"][0]["originCountry"] is None
    assert parsed["header"]["grossWeight"] == "12.3400000000"
    assert parsed["rows"][0]["sequence"] == "01" and parsed["rows"][0]["hsCode"] == "0012345678"


@pytest.mark.parametrize(
    "field,value",
    [
        ("importedAt", "2026-12-09T01:00:00Z"),
        ("priceEditedAt", "2026-12-09T01:00:00Z"),
        ("versionNo", 0),
        ("versionNo", True),
        ("versionNo", "2"),
        ("versionId", "ABCDEF" * 10),
        ("declarationId", "a" * 63),
        ("declarationId", "A" * 64),
        ("returnVersionId", "b" * 64),
        ("confirmedAt", "2026-12-09T10:00:00"),
        ("publishedAt", "2026-02-30T03:00:00Z"),
        ("confirmedAt", None),
        ("rows", []),
    ],
)
def test_invalid_two_table_response_is_rejected(field, value):
    raw = record()
    raw[field] = value
    with pytest.raises(ValidationError):
        LogisticsDeclaration.model_validate(raw)


def test_row_limit_and_header_numeric_strings():
    raw = record()
    raw["rows"] *= 500
    assert len(LogisticsDeclaration.model_validate(raw).rows) == 500
    raw["rows"].append(deepcopy(raw["rows"][0]))
    with pytest.raises(ValidationError):
        LogisticsDeclaration.model_validate(raw)
    raw = record()
    raw["header"]["grossWeight"] = 12.34
    with pytest.raises(ValidationError):
        LogisticsDeclaration.model_validate(raw)


def test_page_cannot_exceed_limit_and_does_not_replace_previous_source(flow):
    run(flow, [record()])
    flow.responses.append(page([record(version="v2"), record("d2")]))
    job = start(flow, limit=1)
    flow.jobs.step()
    failed = flow.jobs.read("admin", job["requestId"])
    assert failed["phase"] == "failed" and "超过本页" in failed["error"]
    assert count(flow, logistics_declarations) == count(flow, logistics_versions) == 1


def test_old_job_is_stopped_without_fetching_or_reusing_its_cursor(flow):
    flow.responses.append(page([record()], True, "old-cursor"))
    job = start(flow)
    flow.jobs.step()
    with flow.context.engine.begin() as connection:
        connection.execute(update(logistics_jobs).values(protocol=LEGACY_PROTOCOL))
    flow.jobs.step()
    assert len(flow.calls) == 1 and count(flow, logistics_pages) == 1
    assert flow.jobs.read("admin", job["requestId"])["phase"] == "failed"
    with pytest.raises(ApiError, match="旧接口轮次"):
        start(flow, request_id=job["requestId"])
    assert count(flow, logistics_declarations) == 0


def test_legacy_plan_never_auto_enqueues_final_protocol(flow):
    flow.plans.save("admin", LogisticsPlan(revision=0, enabled=True, times=["02:00"]))
    with flow.context.engine.begin() as connection:
        previous = logistics_plan_dao.get(connection, flow.jobs.scope)
        logistics_plan_dao.save(connection, flow.jobs.scope, previous, {"protocol": LEGACY_PROTOCOL})
    flow.plans.tick(datetime(2099, 1, 1))
    assert count(flow, logistics_jobs) == 0
    assert not flow.plans.configuration("admin")["plan"]["enabled"]


def test_legacy_sources_require_manual_confirmation_and_are_never_marked_revoked(flow):
    old = legacy(flow)
    with pytest.raises(ApiError, match="人工核对"):
        start(flow)

    with pytest.raises(ApiError, match="人工核对"):
        flow.plans.save("admin", LogisticsPlan(revision=0, enabled=True, times=["02:00"]))
    result = run(flow, [record()], "CN-001")
    assert result["result"]["missing"] == 0
    rows = flow.sources.list("admin", "", 1, 20)["items"]
    assert len(rows) == 2
    old_row = next(row for row in rows if row["external_id"] == old["declarationId"])
    final = next(row for row in rows if row["protocol"] == FINAL_PROTOCOL)
    assert old_row["is_active"] and old_row["version_id"] == "old-return-version"
    assert final["review_required"] and final["version_no"] == 1
    state = flow.plans.configuration("admin")["cutover"]
    body = LogisticsCutoverConfirmation(
        requestId=str(uuid4()),
        legacyDigest=state["legacyDigest"],
        reviewed=True,
        reference="人工映射核对表 EC-001",
    )
    with pytest.raises(ApiError):
        flow.jobs.cutover.confirm("service:feishu", body)
    confirmed = flow.jobs.cutover.confirm("admin", body)
    assert confirmed["confirmed"] and confirmed["confirmation"]["reviewedBy"] == "admin"
    assert not flow.plans.configuration("admin")["plan"]["enabled"]
    assert run(flow, [record()])["result"]["missing"] == 0
    assert flow.sources.detail("admin", old_row["id"])["declaration"]["snapshot"] == old
    # 审核确认不修改任何逐份资料的待复核状态，不自动开票。
    assert flow.sources.detail("admin", final["id"])["declaration"]["review_required"]
    assert count(flow, logistics_declarations) == 2


def test_same_container_titles_keep_their_own_numbers_versions_and_saved_precision(flow):
    first, second = record(), record("d2", version="v2")
    first["customsTitle"] = "采购抬头甲"
    second["customsTitle"] = "采购抬头乙"
    second["declarationNo"] = "009999999999999999"
    second["rows"][0].update(
        quantity="3.0000000000", unitPrice="1.3330000000", totalAmount="4.0100000000", taxMode="照章征税"
    )
    result = run(flow, [first, second], "CN-001")
    assert result["phase"] == "completed" and result["result"]["created"] == 2
    rows = flow.sources.list("admin", "CN-001", 1, 20)["items"]
    found = {row["customs_title"]: row for row in rows}
    assert found["采购抬头甲"]["declaration_no"] == first["declarationNo"]
    assert found["采购抬头乙"]["declaration_no"] == second["declarationNo"]
    assert found["采购抬头乙"]["version_no"] == 2
    saved = flow.sources.detail("admin", found["采购抬头乙"]["id"])["declaration"]["snapshot"]
    assert saved["versionId"] == second["versionId"] and saved["importedAt"] is None
    assert saved["rows"][0]["totalAmount"] == "4.0100000000" and saved["rows"][0]["taxMode"] == "照章征税"


def test_confirmation_requires_an_explicit_boolean_and_preserves_previous_audit(flow):
    old = legacy(flow)
    state = flow.plans.configuration("admin")["cutover"]
    for value in (False, 1, "true"):
        with pytest.raises(ValidationError):
            LogisticsCutoverConfirmation(
                requestId=str(uuid4()), legacyDigest=state["legacyDigest"], reviewed=value, reference="审核表"
            )
    body = LogisticsCutoverConfirmation(
        requestId=str(uuid4()), legacyDigest=state["legacyDigest"], reviewed=True, reference="首轮审核表"
    )
    flow.jobs.cutover.confirm("admin", body)
    assert flow.jobs.cutover.confirm("admin", body)["confirmation"]["requestId"] == body.requestId
    legacy(flow, "another-old-id", 90002)
    changed = flow.plans.configuration("admin")["cutover"]
    next_body = LogisticsCutoverConfirmation(
        requestId=str(uuid4()), legacyDigest=changed["legacyDigest"], reviewed=True, reference="更新审核表"
    )
    receipt = flow.jobs.cutover.confirm("admin", next_body)["confirmation"]
    assert receipt["history"][0]["reference"] == "首轮审核表"
    with flow.context.engine.connect() as connection:
        source = (
            connection.execute(
                select(logistics_declarations).where(
                    logistics_declarations.c.external_id == old["declarationId"]
                )
            )
            .mappings()
            .one()
        )
    assert source["review_required"]


def test_legacy_review_confirmation_expires_if_legacy_evidence_changes(flow):
    legacy(flow)
    state = flow.plans.configuration("admin")["cutover"]
    body = LogisticsCutoverConfirmation(
        requestId=str(uuid4()), legacyDigest=state["legacyDigest"], reviewed=True, reference="人工核对表"
    )
    flow.jobs.cutover.confirm("admin", body)
    legacy(flow, "another-old-id", 90002)
    with pytest.raises(ApiError, match="范围已变化"):
        flow.jobs.cutover.confirm("admin", body)
    with pytest.raises(ApiError, match="人工核对"):
        start(flow)


def test_old_source_is_unresolved_rather_than_a_current_final_origin(flow):
    old = legacy(flow)
    with flow.context.engine.connect() as connection:
        origin = customs_origins_by_number(
            connection, [old["declarationNo"]], logistics_scope=flow.jobs.scope
        )[old["declarationNo"]]
    assert origin["sourceSystem"] == "unresolved" and "旧回传" in origin["sourceReason"]


def test_source_rows_are_validated_and_saved_with_stable_ids(flow):
    raw = record()
    raw["rows"][0].update(
        sku="SKU-A",
        mergedSkus="SKU-A、SKU-B",
        model="型号",
        purchaseTitle="甲抬头",
        sources=[
            {
                "poLineId": "po-line-1",
                "packingLineId": "pack-1",
                "purchaseOrderNo": "PO-2026-0001",
                "customOrderNo": "YJ-0001",
                "supplier": "供应商A",
                "skuCode": "SKU-A",
                "taxIncludedUnitPrice": "12.5000000000",
                "taxIncludedAmount": "125.0000000000",
                "quantity": "10.0000000000",
                "unit": "件",
                "allocatedQuantity": "10.0000000000",
            },
            {
                "poLineId": "po-line-2",
                "packingLineId": "pack-2",
                "purchaseOrderNo": "PO-2026-0002",
                "supplier": "供应商A",
                "skuCode": "SKU-B",
                "taxIncludedUnitPrice": "9.0000000000",
                "taxIncludedAmount": "45.0000000000",
                "quantity": "5.0000000000",
                "unit": "件",
                "allocatedQuantity": "5.0000000000",
            },
        ],
    )
    parsed = LogisticsDeclaration.model_validate(raw).model_dump()
    assert parsed["rows"][0]["sources"][0]["taxIncludedUnitPrice"] == "12.5000000000"
    assert run(flow, [raw], "CN-001")["result"]["created"] == 1
    with flow.context.engine.connect() as connection:
        head = connection.execute(select(logistics_declarations)).mappings().one()
        saved = (
            connection.execute(
                select(logistics_declaration_sources)
                .where(logistics_declaration_sources.c.declaration_id == head["id"])
                .order_by(logistics_declaration_sources.c.id)
            )
            .mappings()
            .all()
        )
    assert [(row["po_line_id"], row["packing_line_id"]) for row in saved] == [
        ("po-line-1", "pack-1"),
        ("po-line-2", "pack-2"),
    ]
    with flow.context.engine.connect() as connection:
        sources = logistics_declaration_sources_by_ids(connection, [head["id"]])
        assert [row["purchase_order_no"] for row in sources[head["id"]]] == [
            "PO-2026-0001",
            "PO-2026-0002",
        ]


@pytest.mark.parametrize("unlinked", [None, []])
def test_source_without_po_line_id_is_valid_and_saved(flow, unlinked):
    """上游只给箱单行 ID + PO 号时，来源行完整、开票资料齐全。"""
    raw = record()
    raw["rows"][0]["sources"] = [
        {
            "poLineId": None,
            "packingLineId": "local:1836:20261127:01",
            "purchaseOrderNo": "1731938969",
            "customOrderNo": "POE20260828065",
            "supplier": "河北亿晨体育用品有限公司",
            "skuCode": "CBC005-051",
            "taxIncludedUnitPrice": "64.4100000000",
            "taxIncludedAmount": "19323.0000000000",
            "quantity": "300.0000000000",
            "unit": "套",
            "allocatedQuantity": "300.0000000000",
        }
    ]
    raw["rows"].insert(0, {**raw["rows"][0], "sequence": "00", "sources": unlinked})
    job = run(flow, [raw], "CN-001")
    assert job["statusLabel"] == "完整完成"
    result = job["result"]
    assert result.get("invoicingFailed", 0) == 0
    assert result.get("invoicingIssues", []) == []
    with flow.context.engine.connect() as connection:
        head = connection.execute(select(logistics_declarations)).mappings().one()
        sources = logistics_declaration_sources_by_ids(connection, [head["id"]])[head["id"]]
    assert len(sources) == 1
    assert sources[0]["po_line_id"] is None
    assert sources[0]["packing_line_id"] == "local:1836:20261127:01"
    assert sources[0]["purchase_order_no"] == "1731938969"
    assert sources[0]["sku_code"] == "CBC005-051"
    assert [line["sequence"] for line in head["snapshot"]["rows"]] == ["00", "01"]
    assert head["snapshot"]["rows"][0]["sources"] == unlinked


def test_empty_sources_are_saved_as_no_rows_and_do_not_break_idempotency(flow):
    first = run(flow, [record()], "CN-001")
    assert first["result"]["invoicingFailed"] == 1
    assert "rows[0].sources" in first["result"]["invoicingIssues"][0]["fields"][0]
    with flow.context.engine.connect() as connection:
        head = connection.execute(select(logistics_declarations)).mappings().one()
        sources = logistics_declaration_sources_by_ids(connection, [head["id"]])
    assert sources.get(head["id"], []) == []
    repeated = run(flow, [record()], "CN-001")["result"]
    assert (repeated["created"], repeated["updated"], repeated["missing"]) == (0, 0, 0)
    assert repeated["invoicingFailed"] == 1


def test_historical_issue_rows_use_the_job_snapshot_for_product_and_sequence(flow):
    raw = record()
    raw["rows"][0]["sequence"] = "006"
    raw["rows"][0]["declarationName"] = "当时的申报品名"
    first = run(flow, [raw], "CN-001")
    # 历史诊断只保存显示范围与原始字段，没有资料 ID。
    with flow.context.engine.begin() as connection:
        original = connection.scalar(
            select(logistics_jobs.c.result).where(logistics_jobs.c.request_id == first["requestId"])
        )
        original["invoicingIssues"][0].pop("declarationId")
        connection.execute(
            update(logistics_jobs)
            .where(logistics_jobs.c.request_id == first["requestId"])
            .values(result=original)
        )
    raw["rows"][0]["declarationName"] = "后续的新申报品名"
    run(flow, [raw], "CN-001")

    result = flow.jobs.read("admin", first["requestId"])["result"]
    assert result["invoicingIssues"][0]["rows"] == [
        {
            "rowNumber": 1,
            "sequence": "006",
            "productName": "当时的申报品名",
            "reasons": ["缺少采购订单或箱单来源行"],
        }
    ]


def test_missing_source_subfields_are_reported_without_losing_snapshot(flow):
    raw = record()
    raw["rows"][0]["sources"] = [{"poLineId": "po-1", "packingLineId": "pack-1"}]
    raw["rows"].append({**raw["rows"][0], "sequence": "02", "sources": []})
    result = run(flow, [raw], "CN-001")["result"]
    assert result["invoicingFailed"] == 1
    fields = result["invoicingIssues"][0]["fields"]
    assert any("purchaseOrderNo" in field for field in fields)
    assert any("taxIncludedAmount" in field for field in fields)
    rows = result["invoicingIssues"][0]["rows"]
    assert len(rows) == 1
    assert rows[0]["productName"] == raw["rows"][0]["declarationName"]
    assert "来源第 1 行缺少采购订单号" in rows[0]["reasons"]
    assert "来源第 1 行缺少含税金额" in rows[0]["reasons"]
    with flow.context.engine.connect() as connection:
        saved = connection.execute(select(logistics_declarations.c.snapshot)).scalar_one()
    assert saved["rows"][0]["sources"][0]["poLineId"] == "po-1"
