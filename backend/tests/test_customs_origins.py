"""来源归属与合同号：同抬头并存、环境隔离、重号阻断及当前版本筛选。"""

from functools import partial
from types import SimpleNamespace

import pytest
from backend.app import create_events
from backend.integrations.logistics.contract import FINAL_PROTOCOL
from backend.modules.review.dto.customs_receipt_dto import (
    CustomsApproveRequest,
    CustomsImportRequest,
    CustomsReceiptQuery,
    CustomsRematchRequest,
)
from backend.modules.review.entity.customs_receipt import customs_receipts
from backend.modules.review.service.customs_approval_service import CustomsApprovalService
from backend.modules.review.service.customs_receipt_service import CustomsReceiptService
from backend.modules.source.public import customs_origins_by_number, logistics_declarations_by_ids
from backend.modules.source.service.logistics_declaration_service import on_logistics_declarations_fetched
from backend.modules.sync.public import LogisticsSnapshotCompleted
from backend.tests.test_customs_approval import approve, body, current, finance
from backend.tests.test_customs_approval import world as world
from backend.tests.test_customs_receipts import HEADERS, row, xlsx
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import bundle, customs, purchase, save
from backend.tests.test_source_storage import ns as ns
from sqlalchemy import select


def logistics(engine, number="LOG001", *, scope="current", identity="log-1"):
    with engine.begin() as connection:
        on_logistics_declarations_fetched(
            connection,
            SimpleNamespace(
                scope=scope,
                protocol=FINAL_PROTOCOL,
                job_id=1,
                records=[
                    {
                        "declarationId": identity,
                        "returnVersionId": "v1",
                        "containerNo": "CN-001",
                        "declarationNo": number,
                        "customsTitle": "同一抬头",
                        "rows": [
                            {
                                "sequence": "1",
                                "declarationName": "相纸",
                                "declarationUnit": "张",
                                "quantity": "10",
                                "unitPrice": "10",
                                "totalAmount": "100",
                                "currency": "USD",
                                "hsCode": "4810990000",
                            }
                        ],
                    }
                ],
            ),
        )


def service(engine, scope="current"):
    return CustomsReceiptService(
        engine,
        title_reader=lambda: [{"id": "100", "name": "同一抬头"}],
        origin_reader=partial(customs_origins_by_number, logistics_scope=scope),
        logistics_reader=partial(logistics_declarations_by_ids, logistics_scope=scope),
    )


def import_rows(receipts, values, headers=HEADERS):
    return receipts.import_file(
        CustomsImportRequest(
            titleId="100",
            filename="海关.xlsx",
            content=xlsx(values, headers=headers),
        ),
        "admin",
    )


def test_same_title_can_contain_ns_trade_and_logistics_ecommerce(schema_engine, ns):
    save(ns, schema_engine, bundle([purchase()], [customs("870")]))
    logistics(schema_engine)
    receipts = service(schema_engine)
    import_rows(receipts, [row("REAL870", "01", "相纸", "张", 10), row("LOG001", "01", "相纸", "张", 10)])
    items = {item.declarationNo: item for item in receipts.browse(CustomsReceiptQuery(titleId="100")).items}
    assert len(items) == 2
    assert (items["REAL870"].sourceSystem, items["REAL870"].businessLine) == ("ns", "trade")
    assert (items["LOG001"].sourceSystem, items["LOG001"].businessLine) == ("logistics", "ecommerce")
    assert items["REAL870"].titleName == items["LOG001"].titleName == "同一抬头"
    progress = items["LOG001"].approvalProgress
    assert progress.status == "waiting_customs" and progress.taskIds == []
    assert progress.finance.label == "不适用（电商单审）"
    assert progress.customs.status == "pending"
    # 电商明细比对与单审已接入：来源唯一且两侧一致时可审核。
    assert items["LOG001"].approval.allowed
    assert (items["LOG001"].status, items["LOG001"].statusLabel) == ("matched", "一致")
    with schema_engine.connect() as connection:
        head = (
            connection.execute(select(customs_receipts).where(customs_receipts.c.declaration_no == "LOG001"))
            .mappings()
            .one()
        )
        assert head["ns_declaration_id"] is None
        assert head["match_result"]["businessLine"] == "ecommerce"
        assert head["match_result"]["sourceRecordNo"] == "CN-001"
        assert head["match_result"]["sourceLineCount"] == 1


def test_other_logistics_environment_is_not_used_and_missing_not_assumed_trade(schema_engine):
    logistics(schema_engine, scope="old-environment")
    receipts = service(schema_engine)
    import_rows(receipts, [row("LOG001", "01", "相纸", "张", 10)])
    item = receipts.browse(CustomsReceiptQuery()).items[0]
    assert (item.sourceSystem, item.businessLine, item.sourceId) == ("unresolved", "", None)


def test_new_logistics_evidence_blocks_releasing_previous_ns_customs_approval(world):
    assert approve(world, body(current(world))).approved
    logistics(world[0], "REAL870")
    with world[0].begin() as connection:
        world[1].publish(connection, LogisticsSnapshotCompleted(scope="current", job_id=1, container_no=""))
    finance(world)
    from sqlalchemy import text

    with world[0].connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM task_tasks")).scalar() == 0
        assert (
            connection.execute(
                text("SELECT customs_approval_id FROM review_records WHERE status = 'approved'")
            ).scalar()
            is None
        )


def test_other_logistics_environment_does_not_block_current_ns_approval(world):
    engine = world[0]
    logistics(engine, "REAL870", scope="other-environment")
    receipts = service(engine)
    item = receipts.browse(CustomsReceiptQuery()).items[0]
    assert item.sourceSystem == "ns" and item.businessLine == "trade"
    approvals = CustomsApprovalService(engine, world[1], origin_reader=receipts.origin_reader)
    assert approvals.approve_batch(body(item), "admin").approved
    finance(world)
    from sqlalchemy import text

    with engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM task_tasks")).scalar() == 1


def test_management_rebuild_keeps_current_logistics_origin(world):
    from backend.core.config import Settings
    from backend.integrations.logistics.client import LogisticsClient
    from backend.manage import _review_calculations
    from backend.modules.sync.service.logistics_job_service import logistics_scope

    settings = Settings(logistics_base_url="https://logistics.example")
    scope = logistics_scope(LogisticsClient(settings).base_url)
    engine = world[0]
    logistics(engine, scope=scope)
    import_rows(service(engine, scope), [row("LOG001", "01", "相纸", "张", 10)])
    _review_calculations(world[3], settings).rebuild()
    with engine.connect() as connection:
        saved = connection.execute(
            select(customs_receipts.c.match_result, customs_receipts.c.match_status).where(
                customs_receipts.c.declaration_no == "LOG001"
            )
        ).one()
        assert saved.match_status == "matched"
        saved = saved.match_result
        assert saved["sourceSystem"] == "logistics" and saved["businessLine"] == "ecommerce"


@pytest.mark.parametrize(("quantity", "status"), [(10, "matched"), (9, "different")])
def test_logistics_completion_updates_ecommerce_summary_and_filters(schema_engine, quantity, status):
    receipts = service(schema_engine)
    import_rows(receipts, [row("LOG001", "01", "相纸", "张", quantity)])
    before = receipts.browse(CustomsReceiptQuery())
    assert before.items[0].status == "ns_missing" and before.counts.nsMissing == 1

    logistics(schema_engine)
    events = create_events()
    with schema_engine.begin() as connection:
        events.publish(connection, LogisticsSnapshotCompleted(scope="current", job_id=1, container_no=""))

    query = CustomsReceiptQuery(businessLine="ecommerce")
    after = receipts.browse(query)
    assert after.items[0].status == status
    assert after.counts.nsMissing == 0
    assert (after.counts.matched, after.counts.different) == (int(quantity == 10), int(quantity == 9))
    selected = receipts.browse(query.model_copy(update={"status": status}))
    assert selected.total == 1 and selected.items[0].declarationNo == "LOG001"
    assert receipts.browse(query.model_copy(update={"status": "ns_missing"})).total == 0
    if status == "different":
        assert after.counts.quantityMismatch == 1
        assert receipts.browse(query.model_copy(update={"difference": "quantity_mismatch"})).total == 1


def test_completed_logistics_snapshot_refreshes_sql_filters_and_disappearance_restores_ns(world):
    engine = world[0]
    receipts = service(engine)
    before = receipts.browse(CustomsReceiptQuery())
    assert before.counts.matched == 1
    logistics(engine, "REAL870")
    events = create_events()
    with engine.begin() as connection:
        events.publish(connection, LogisticsSnapshotCompleted(scope="current", job_id=1, container_no=""))
    changed = receipts.browse(CustomsReceiptQuery())
    assert changed.items[0].sourceSystem == "ambiguous"
    assert (changed.counts.matched, changed.counts.nsMissing) == (0, 1)
    assert receipts.browse(CustomsReceiptQuery(status="matched")).total == 0
    assert receipts.browse(CustomsReceiptQuery(status="ns_missing")).total == 1
    with engine.begin() as connection:
        events.publish(connection, LogisticsSnapshotCompleted(scope="current", job_id=2, container_no=""))
    restored = receipts.browse(CustomsReceiptQuery(status="matched"))
    assert restored.total == 1 and restored.counts.nsMissing == 0
    assert restored.items[0].sourceSystem == "ns"


def test_same_number_across_sources_blocks_approval_even_when_local_ids_overlap(schema_engine, ns):
    save(ns, schema_engine, bundle([purchase()], [customs("870")]))
    logistics(schema_engine, "REAL870")
    receipts = service(schema_engine)
    import_rows(receipts, [row("REAL870", "01", "墨水", "个", 10, total=15)])
    item = receipts.browse(CustomsReceiptQuery()).items[0]
    assert (item.sourceSystem, item.businessLine, item.sourceId) == ("ambiguous", "", None)
    assert item.status == "ns_duplicate"
    assert not item.approval.allowed and not item.approval.autoAllowed
    approval = CustomsApprovalService(schema_engine, None, origin_reader=receipts.origin_reader)
    result = approval.approve_batch(
        CustomsApproveRequest(items=[{"id": item.id, "token": item.approval.token}], method="manual"), "admin"
    )
    assert not result.approved and "多份" in result.skipped[0].reason
    assert receipts.browse(CustomsReceiptQuery(status="approved")).total == 0
    receipts.rematch(CustomsRematchRequest(ids=[item.id]), "admin")
    with schema_engine.connect() as connection:
        assert connection.execute(select(customs_receipts.c.ns_declaration_id)).scalar() is None


def test_contract_alias_preserves_leading_zero_and_filters_current_version_with_counts(schema_engine):
    receipts = service(schema_engine)
    headers = ["合同协议号" if header == "出口合同号" else header for header in HEADERS]
    first, second = row("REAL001", "01", "相纸", "张", 10), row("REAL002", "01", "相纸", "张", 10)
    first[9], second[9] = "000A_%", "000AB"
    import_rows(receipts, [first, second], headers)
    result = receipts.browse(CustomsReceiptQuery(titleId="100", contractNo="A_%"))
    assert (result.total, result.counts.receipts, result.counts.items) == (1, 1, 1)
    assert result.items[0].contractNo == "000A_%"
    assert result.items[0].groups[0].items[0].contractNo == "000A_%"
    again = import_rows(receipts, [first], headers)
    assert again.unchanged == 1
    first[9] = "NEW-001"
    import_rows(receipts, [first], headers)
    assert receipts.browse(CustomsReceiptQuery(contractNo="000A_%")).total == 0
    assert receipts.browse(CustomsReceiptQuery(contractNo="NEW-001;000AB")).total == 2
    assert receipts.browse(CustomsReceiptQuery(titleId="other", contractNo="NEW-001")).total == 0
