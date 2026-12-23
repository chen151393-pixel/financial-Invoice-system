"""电商开票链路：海关审核通过 → 生成电商子采购单 → 生成电商开票任务。"""

import zipfile
from decimal import Decimal
from io import BytesIO

import pytest
from backend.app import create_events
from backend.core.errors import ApiError
from backend.modules.review.public import EcommerceApproved, EcommerceReceiptLine
from backend.modules.source.entity.logistics_declaration import logistics_declarations
from backend.modules.source.entity.logistics_declaration_source import logistics_declaration_sources
from backend.modules.source.public import SourceDirectory
from backend.modules.task.service import delivery_snapshot
from backend.modules.task.service.ecommerce_contract_context_reader import generate_contracts
from backend.modules.task.service.task_service import TaskService
from backend.tests.review.test_ecommerce_task_recovery import approval_case, approve_finance
from backend.tests.review.test_logistics_customs_match import insert_source
from backend.tests.review.test_logistics_customs_match import row as logistics_row
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import insert, select, text, update


def test_ecommerce_approval_without_sources_does_not_generate_order_or_task(schema_engine):
    events = create_events()
    with schema_engine.begin() as connection:
        insert_source(
            connection, 21, rows=[logistics_row(1, "哑铃", "套", "300.0000000000", "2832.9000000000")]
        )
        with pytest.raises(ApiError, match="rows\\[0\\]\\.sources"):
            events.publish(
                connection,
                EcommerceApproved(
                    receipt_id=1,
                    declaration_no="223120260005227144",
                    logistics_declaration_id=21,
                    approval_id=7,
                    approved_by="user:admin",
                    lines=(
                        EcommerceReceiptLine(
                            item_no="01",
                            name="哑铃",
                            specification=None,
                            deal_quantity=Decimal("300"),
                            deal_unit="套",
                            currency="USD",
                        ),
                    ),
                ),
            )
    with schema_engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM source_purchase_orders")).scalar_one() == 0
        assert connection.execute(text("SELECT count(*) FROM task_tasks")).scalar_one() == 0


def test_ecommerce_approval_uses_po_sources_with_stable_ids(schema_engine):
    with schema_engine.begin() as connection:
        insert_source(
            connection, 22, rows=[logistics_row(1, "哑铃", "套", "300.0000000000", "2832.9000000000")]
        )
        connection.execute(
            insert(logistics_declaration_sources).values(
                [
                    {
                        "declaration_id": 22,
                        "version_id": "v1",
                        "line_no": "01",
                        "po_line_id": "po-1",
                        "packing_line_id": "pack-1",
                        "purchase_order_no": "PO-A",
                        "supplier": "供应商A",
                        "sku_code": "SKU-A",
                        "tax_included_unit_price": "10.0000000000",
                        "tax_included_amount": "1200.0000000000",
                        "quantity": "120.0000000000",
                        "unit": "套",
                        "allocated_quantity": "120.0000000000",
                    },
                    {
                        "declaration_id": 22,
                        "version_id": "v1",
                        "line_no": "01",
                        "po_line_id": "po-2",
                        "packing_line_id": "pack-2",
                        "purchase_order_no": "PO-B",
                        "supplier": "供应商A",
                        "sku_code": "SKU-B",
                        "tax_included_unit_price": "9.0700000000",
                        "tax_included_amount": "1632.6000000000",
                        "quantity": "180.0000000000",
                        "unit": "套",
                        "allocated_quantity": "180.0000000000",
                    },
                ]
            )
        )
        snapshot = connection.execute(
            select(logistics_declarations.c.snapshot).where(logistics_declarations.c.id == 22)
        ).scalar_one()
        snapshot["rows"][0]["sources"] = [
            {
                "poLineId": f"po-{number}",
                "packingLineId": f"pack-{number}",
                "purchaseOrderNo": f"PO-{letter}",
                "customOrderNo": f"PO-{letter}",
                "skuCode": f"SKU-{letter}",
                "supplier": "供应商A",
                "taxIncludedUnitPrice": price,
                "taxIncludedAmount": amount,
                "quantity": quantity,
                "allocatedQuantity": quantity,
                "unit": "套",
            }
            for number, letter, price, amount, quantity in (
                (1, "A", "10", "1200", "120"),
                (2, "B", "9.07", "1632.60", "180"),
            )
        ]
        connection.execute(
            update(logistics_declarations).where(logistics_declarations.c.id == 22).values(snapshot=snapshot)
        )
    _, approvals, request = approval_case(schema_engine)
    assert approvals.approve_batch(request, "user:admin").approved
    approve_finance(approvals, 22)
    with schema_engine.connect() as connection:
        orders = (
            connection.execute(
                text("SELECT * FROM source_purchase_orders WHERE business_line = 'ecommerce' ORDER BY id")
            )
            .mappings()
            .all()
        )
        assert len(orders) == 1
        assert orders[0]["order_no"] == f"EC-22-{orders[0]['supplier_id']}"
        assert orders[0]["company_id"]
        assert all(order["supplier_id"] for order in orders)
        lines = (
            connection.execute(text("SELECT * FROM source_purchase_order_lines ORDER BY id")).mappings().all()
        )
        assert [(line["source_line_key"], Decimal(str(line["amount"]))) for line in lines] == [
            ("pack-1", Decimal("1200.000000")),
            ("pack-2", Decimal("1632.600000")),
        ]
        task_lines = (
            connection.execute(
                text(
                    "SELECT tl.purchase_order_id FROM task_lines tl "
                    "JOIN task_tasks t ON t.id = tl.task_id WHERE t.business_line = 'ecommerce' "
                    "ORDER BY tl.id"
                )
            )
            .mappings()
            .all()
        )
        assert [row["purchase_order_id"] for row in task_lines] == [orders[0]["id"]] * 2
        task_id = connection.execute(text("SELECT id FROM task_tasks")).scalar_one()
        order_id = orders[0]["id"]
        data = delivery_snapshot.load(connection, task_id)
        document = generate_contracts(connection, [order_id], data["scopeTasks"], data["lines"])[order_id][
            "content"
        ]
        with zipfile.ZipFile(BytesIO(document)) as book:
            sheet = book.read("xl/worksheets/sheet1.xml").decode()
        assert sheet.count("哑铃") == 1
        assert "9.44" in sheet and "2832.60" in sheet
        assert "PO-A、PO-B" in sheet and orders[0]["order_no"] not in sheet
    service = TaskService(schema_engine, SourceDirectory(schema_engine), invoice_files_reader=lambda *_: [])
    detail = service.detail(task_id)
    assert len(detail.lines) == 2
    assert len(detail.contractRows) == 1
    contract = detail.contractRows[0]
    assert (contract.name, contract.unit, contract.quantity) == ("哑铃", "套", "300")
    assert (contract.unitPrice, contract.amount) == ("9.44", "2832.60")
    assert [(s.purchaseOrderNo, s.sku, s.quantity, s.amount) for s in contract.sources] == [
        ("PO-A", "SKU-A", "120", "1200"),
        ("PO-B", "SKU-B", "180", "1632.6"),
    ]
    assert detail.task.company == "上海毅烁供应链管理有限公司"
    assert approvals.approve_batch(request, "user:admin").approved
