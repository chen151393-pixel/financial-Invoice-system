"""隔离 SQLite 经真实来源保存、海关导入、双审核门面验证合同取数；不声称 MySQL 并发验收。"""

from decimal import Decimal

import pytest
from backend.core.errors import ApiError
from backend.modules.review.dto.customs_receipt_dto import CustomsApproveRequest, CustomsReceiptQuery
from backend.modules.review.public import contract_customs_context
from backend.modules.review.service.customs_approval_service import CustomsApprovalService
from backend.modules.review.service.customs_receipt_service import CustomsReceiptService
from backend.modules.source.entity.purchase_order_line import purchase_order_lines
from backend.modules.source.policy.contract_line_policy import build_items
from backend.modules.task.service.contract_context_reader import ContractContextReader
from backend.tests.test_customs_receipts import _import, row
from backend.tests.test_source_storage import ACCOUNT
from backend.tests.test_task import app_services as app_services
from backend.tests.test_task import approved as approved
from backend.tests.test_task import engine as engine
from backend.tests.test_task import ns as ns
from sqlalchemy import update


def test_real_source_links_and_actual_customs_rows_feed_contract_items(engine, approved):
    context = ContractContextReader(engine).read(ACCOUNT, "870", "REAL870")
    local = context["source"]["purchase_lines"]
    data = {
        "ns_id": "200",
        "head": {"custrecord_swc_subpo_vendor": {"refName": context["source"]["orders"][0]["supplier_name"]}},
        "parent": {"class": {"refName": context["source"]["orders"][0]["company_name"]}},
        "contract_context": context,
        "lines": [
            {
                "id": line["source_line_key"],
                "name": line["declaration_name"],
                "quantity": line["declared_quantity"],
                "amount": line["amount"],
            }
            for line in local
        ],
    }
    items = build_items(data)
    assert [(item["declareName"], item["quantity"], item["unit"], item["amount"]) for item in items] == [
        ("墨水", "10", "个", "100.50"),
        ("清洗液", "10", "个", "20.00"),
    ]
    assert [item["specification"] for item in items] == ["", ""]
    assert all(line["specification"] == "型号" for line in context["source"]["customs_lines"])
    assert sum(Decimal(item["amount"]) for item in items) == Decimal("120.50")


def test_contract_context_rejects_changed_source_and_wrong_ns_identity(engine, approved):
    reader = ContractContextReader(engine)
    assert reader.read(ACCOUNT, "870", "REAL870")["customs_lines"]
    with pytest.raises(ApiError, match="账套身份不一致"):
        reader.read("another-account", "870", "REAL870")
    with pytest.raises(ApiError, match="账套身份不一致"):
        reader.read(ACCOUNT, "871", "REAL870")
    with engine.begin() as connection:
        connection.execute(update(purchase_order_lines).values(amount=purchase_order_lines.c.amount + 1))
    with pytest.raises(ApiError, match="当前海关回执尚未完成对应来源的审核"):
        reader.read(ACCOUNT, "870", "REAL870")


def test_contract_reader_returns_only_current_approved_receipt_revision(engine, app_services, approved):
    first = ContractContextReader(engine).read(ACCOUNT, "870", "REAL870")
    rows = [row("REAL870", "01", "墨水", "个", 10), row("REAL870", "02", "清洗液", "个", 10)]
    rows[0][8] = "海关回执修订型号"
    _import(CustomsReceiptService(engine), rows)
    with pytest.raises(ApiError, match="当前海关回执尚未完成"):
        ContractContextReader(engine).read(ACCOUNT, "870", "REAL870")
    current = CustomsReceiptService(engine).browse(CustomsReceiptQuery(declarationNo="REAL870")).items[0]
    CustomsApprovalService(engine, app_services["review"].events).approve_batch(
        CustomsApproveRequest(
            items=[{"id": current.id, "token": current.approval.token}],
            method="manual",
            note="隔离确认新海关规格",
        ),
        "user:admin",
    )
    second = ContractContextReader(engine).read(ACCOUNT, "870", "REAL870")
    assert second["revision"] == first["revision"] + 1
    assert second["customs_lines"][0]["specification"] == "海关回执修订型号"
    assert first["customs_lines"][0]["specification"] == ""
    assert "total" not in second["customs_lines"][0]
    assert "deal_total" not in second["customs_lines"][0]
    with engine.connect() as connection:
        assert contract_customs_context(connection, "不存在的报关号", source_sha256="unused") is None
