"""毅烁、泽尔回执按抬头归入电商，审核仍要求唯一有效物流来源。"""

import pytest
from backend.modules.review.dto.customs_receipt_dto import CustomsReceiptQuery, CustomsRematchRequest
from backend.modules.review.entity.customs_receipt import customs_receipts
from backend.modules.review.service.customs_approval_service import CustomsApprovalService
from backend.tests.test_customs_approval import approve, body, current, finance
from backend.tests.test_customs_approval import world as world
from backend.tests.test_customs_origins import import_rows, logistics, service
from backend.tests.test_customs_receipts import row
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_source_storage import ns as ns
from sqlalchemy import select, text, update

TITLES = [
    ("上海毅烁供应链管理有限公司", "毅烁"),
    ("上海泽尔电子商务有限公司", "泽尔"),
]
NUMBER = "223120260005219626"


@pytest.mark.parametrize(("title", "short_name"), TITLES)
def test_ecommerce_title_waits_for_logistics_and_matches_after_sync(schema_engine, title, short_name):
    receipts = service(schema_engine)
    receipts.title_reader = lambda: [{"id": "100", "name": title}]
    result = import_rows(receipts, [row(NUMBER, "01", "相纸", "张", 10)])
    assert result.declarations[0].statusLabel == "待匹配物流"
    # 其他公司仍按真实来源判定。
    receipts.title_reader = lambda: [{"id": "100", "name": "上海绎色数码科技有限公司"}]
    import_rows(receipts, [row("223120260005207259", "01", "相纸", "张", 10)])
    query = CustomsReceiptQuery(businessLine="ecommerce", status="ns_missing")
    page = receipts.browse(query)
    assert page.total == page.counts.receipts == page.counts.nsMissing == page.counts.items == 1
    assert receipts.browse(CustomsReceiptQuery(businessLine="trade")).total == 0
    item = page.items[0]
    assert short_name in item.sourceReason and short_name in item.approval.reason
    assert item.declarationNo == NUMBER and item.businessLine == "ecommerce"
    assert item.sourceSystem == "unresolved" and item.sourceId is None and not item.nsRecordNo
    assert item.statusLabel == item.groups[0].label == "待匹配物流"
    assert "NS" not in item.groups[0].note + item.statusNote + item.approval.reason
    assert item.approvalProgress.finance.label == "待海关审核"
    assert item.approvalProgress.status == "blocked"
    assert item.approvalProgress.reason == item.approvalProgress.customs.reason == item.approval.reason
    assert not item.approval.allowed and not item.approval.autoAllowed
    approvals = CustomsApprovalService(schema_engine, None, origin_reader=receipts.origin_reader)
    for method in ("manual", "auto"):
        outcome = approvals.approve_batch(body(item, method), "admin")
        assert not outcome.approved and "物流" in outcome.skipped[0].reason
    # 既有回执即使尚未重算来源，也须被实时归入电商。
    with schema_engine.begin() as connection:
        connection.execute(
            update(customs_receipts)
            .where(customs_receipts.c.declaration_no == NUMBER)
            .values(match_result={"sourceSystem": "unresolved", "businessLine": ""})
        )
    assert receipts.browse(query).items[0].businessLine == "ecommerce"
    logistics(schema_engine, NUMBER)
    receipts.rematch(CustomsRematchRequest(ids=[item.id]), "admin")
    matched = receipts.browse(CustomsReceiptQuery(businessLine="ecommerce", status="matched"))
    assert matched.total == matched.counts.matched == 1
    assert matched.items[0].sourceSystem == "logistics" and matched.items[0].sourceId
    assert matched.items[0].approval.allowed
    assert receipts.browse(query).total == 0


@pytest.mark.parametrize(("title", "short_name"), TITLES)
def test_old_ecommerce_receipt_does_not_use_ns_approval(world, title, short_name):
    engine, _, receipts, _ = world
    assert approve(world, body(current(world))).approved
    # 模拟旧规则已落库的 NS 关联，不允许用旧审核放行电商回执。
    with engine.begin() as connection:
        spaced_title = title.replace(short_name, f" {short_name} ")
        connection.execute(update(customs_receipts).values(title_name=spaced_title))
    page = receipts.browse(CustomsReceiptQuery(businessLine="ecommerce", status="ns_missing"))
    assert page.total == page.counts.nsMissing == 1 and page.counts.matched == page.counts.approved == 0
    item = page.items[0]
    assert short_name in item.sourceReason and short_name in item.approval.reason
    assert item.sourceSystem == "ambiguous" and item.sourceId is None
    assert not item.approval.approved and not item.approval.allowed
    assert not approve(world, body(item, "manual")).approved
    assert receipts.browse(CustomsReceiptQuery(status="matched")).total == 0
    assert receipts.browse(CustomsReceiptQuery(businessLine="trade")).total == 0
    finance(world)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT COUNT(*) FROM task_tasks")) == 0
    receipts.rematch(CustomsRematchRequest(ids=[item.id]), "admin")
    with engine.connect() as connection:
        head = connection.execute(select(customs_receipts)).mappings().one()
        assert head["match_result"]["businessLine"] == "ecommerce"
        assert head["ns_declaration_id"] is None
