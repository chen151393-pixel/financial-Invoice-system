"""电商合同不落盘：通知时按当前子采购单实时生成，并据此判定依据与完结。"""

import zipfile
from decimal import Decimal
from io import BytesIO

from backend.app import create_events
from backend.modules.review.public import EcommerceApproved, EcommerceReceiptLine
from backend.modules.source.entity.logistics_declaration import logistics_declarations
from backend.modules.source.entity.logistics_declaration_source import logistics_declaration_sources
from backend.modules.source.public import ecommerce_contract_names, ecommerce_contracts
from backend.modules.task.policy.document_policy import missing_documents
from backend.modules.task.service import basis_guard, delivery_snapshot
from backend.tests.review.test_logistics_customs_match import SCOPE, insert_source
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import insert, select, text, update


def _approve(connection, head_id, supplier="供应商A"):
    snapshot = connection.execute(
        select(logistics_declarations.c.snapshot).where(logistics_declarations.c.id == head_id)
    ).scalar_one()
    snapshot["rows"][0]["sources"] = [
        {
            "poLineId": f"po-{head_id}",
            "packingLineId": f"pack-{head_id}",
            "purchaseOrderNo": "POB20260424035",
            "supplier": supplier,
            "taxIncludedUnitPrice": "10",
            "taxIncludedAmount": "1200",
            "quantity": "120",
            "allocatedQuantity": "120",
            "unit": "套",
        }
    ]
    connection.execute(
        update(logistics_declarations).where(logistics_declarations.c.id == head_id).values(snapshot=snapshot)
    )
    connection.execute(
        insert(logistics_declaration_sources).values(
            declaration_id=head_id,
            version_id="v1",
            line_no="1",
            po_line_id=f"po-{head_id}",
            packing_line_id=f"pack-{head_id}",
            purchase_order_no="POB20260424035",
            supplier=supplier,
            sku_code="SKU-A",
            tax_included_unit_price="10.0000000000",
            tax_included_amount="1200.0000000000",
            quantity="120.0000000000",
            unit="套",
            allocated_quantity="120.0000000000",
        )
    )
    create_events().publish(
        connection,
        EcommerceApproved(
            receipt_id=1,
            declaration_no="223120260005227144",
            logistics_declaration_id=head_id,
            approval_id=head_id,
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


def _order_id(connection, head_id):
    return connection.execute(
        text("SELECT id FROM source_purchase_orders WHERE logistics_declaration_id = :head").bindparams(
            head=head_id
        )
    ).scalar()


def test_contract_is_rendered_on_demand_without_archive(schema_engine):
    with schema_engine.begin() as connection:
        insert_source(connection, 21)
        _approve(connection, 21)
    with schema_engine.connect() as connection:
        order_id = _order_id(connection, 21)
        contracts = ecommerce_contracts(connection, [order_id])
        contract = contracts[order_id]
        # 采购单号、供应商、柜号都来自当前数据，不读取任何共享盘文件
        assert contract["order_no"] == "POB20260424035"
        assert contract["supplier"] == "供应商A"
        assert contract["container_no"] == "1836"
        with zipfile.ZipFile(BytesIO(contract["content"])) as workbook:
            sheet = workbook.read("xl/worksheets/sheet1.xml").decode()
        assert "POB20260424035" in sheet
        assert "223120260005227144" in sheet
        assert "哑铃" in sheet
        assert ecommerce_contract_names(connection, [order_id]) == {order_id: "1836_供应商A.xlsx"}


def test_notification_attachment_uses_generated_contract(schema_engine):
    with schema_engine.begin() as connection:
        insert_source(connection, 22)
        _approve(connection, 22)
    with schema_engine.connect() as connection:
        order_id = _order_id(connection, 22)
        data = {
            "task": {"business_line": "ecommerce"},
            "lines": [{"purchase_order_id": order_id}],
            "documents": [],
        }
        files, contents = delivery_snapshot.read_files(data, None, connection)
        assert files[0]["filename"] == "1836_供应商A.xlsx"
        assert files[0]["size"] == len(contents[0])
        assert contents[0][:2] == b"PK"


def test_ecommerce_completion_only_requires_signed_contract():
    assert missing_documents([7], set(), {}, set(), "ecommerce") == ["回签合同"]
    assert missing_documents([7], set(), {}, {7}, "ecommerce") == []
    # 外贸口径不变：合同、报关资料与回签合同都缺
    assert missing_documents([7], set(), {}, set()) == [
        "子采购合同",
        "报关单",
        "销售合同",
        "报关发票（NS 下载）",
        "回签合同",
    ]


def test_ecommerce_basis_requires_current_customs_approval(schema_engine):
    with schema_engine.begin() as connection:
        insert_source(connection, 23)
    with schema_engine.connect() as connection:
        task = {
            "id": 1,
            "customs_approval_id": 900,
            "logistics_declaration_id": 23,
            "source_scope": SCOPE,
            "business_line": "ecommerce",
        }
        # 没有对应海关审核记录时，电商任务不能保存通知或发送
        assert basis_guard._ecommerce_reason(connection, task) == basis_guard.CHANGED
