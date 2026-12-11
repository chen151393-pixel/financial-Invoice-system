"""电商开票链路：海关审核通过 → 生成电商子采购单 → 生成电商开票任务。"""

from decimal import Decimal

import pytest
from backend.app import create_events
from backend.core.errors import ApiError
from backend.modules.review.public import EcommerceApproved, EcommerceReceiptLine
from backend.modules.source.entity.logistics_declaration import logistics_declarations
from backend.modules.source.entity.logistics_declaration_source import logistics_declaration_sources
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
    events = create_events()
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
        events.publish(
            connection,
            EcommerceApproved(
                receipt_id=1,
                declaration_no="223120260005227144",
                logistics_declaration_id=22,
                approval_id=8,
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
        orders = (
            connection.execute(
                text("SELECT * FROM source_purchase_orders WHERE business_line = 'ecommerce' ORDER BY id")
            )
            .mappings()
            .all()
        )
        assert [order["order_no"] for order in orders] == ["PO-A", "PO-B"]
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
        assert [row["purchase_order_id"] for row in task_lines] == [
            orders[0]["id"],
            orders[1]["id"],
        ]
