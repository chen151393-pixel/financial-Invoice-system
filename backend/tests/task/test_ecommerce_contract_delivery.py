"""电商合同不落盘：通知时按当前子采购单实时生成，并据此判定依据与完结。"""

import zipfile
from io import BytesIO

import pytest
from backend.modules.source.entity.logistics_declaration import logistics_declarations
from backend.modules.source.entity.logistics_declaration_source import logistics_declaration_sources
from backend.modules.source.policy.ecommerce_contract_policy import signing_date, view
from backend.modules.source.public import SourceDirectory, ecommerce_contract_names
from backend.modules.task.policy.document_policy import missing_documents
from backend.modules.task.service import basis_guard, delivery_snapshot
from backend.modules.task.service.ecommerce_contract_context_reader import generate_contracts
from backend.modules.task.service.notification_service import NotificationService
from backend.modules.task.service.task_service import TaskService
from backend.tests.review.test_ecommerce_task_recovery import approval_case, approve_finance
from backend.tests.review.test_logistics_customs_match import SCOPE, insert_source
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from backend.tests.test_task import USER, draft
from openpyxl import load_workbook
from sqlalchemy import insert, select, text, update


def _prepare(connection, head_id, supplier="供应商A"):
    snapshot = connection.execute(
        select(logistics_declarations.c.snapshot).where(logistics_declarations.c.id == head_id)
    ).scalar_one()
    snapshot["rows"][0]["sources"] = [
        {
            "poLineId": f"po-{head_id}",
            "packingLineId": f"pack-{head_id}",
            "purchaseOrderNo": "1731938969",
            "customOrderNo": "POE20260622018",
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
            purchase_order_no="1731938969",
            custom_order_no="POE20260622018",
            supplier=supplier,
            sku_code="SKU-A",
            tax_included_unit_price="10.0000000000",
            tax_included_amount="1200.0000000000",
            quantity="120.0000000000",
            unit="套",
            allocated_quantity="120.0000000000",
        )
    )


def _approve(engine, head_id):
    with engine.begin() as connection:
        insert_source(connection, head_id)
        _prepare(connection, head_id)
    _, approvals, request = approval_case(engine)
    assert approvals.approve_batch(request, "user:admin").approved
    approve_finance(approvals, head_id)


def _order_id(connection, head_id):
    return connection.execute(
        text("SELECT id FROM source_purchase_orders WHERE logistics_declaration_id = :head").bindparams(
            head=head_id
        )
    ).scalar()


def test_contract_is_rendered_on_demand_without_archive(schema_engine):
    _approve(schema_engine, 21)
    with schema_engine.connect() as connection:
        order_id = _order_id(connection, 21)
        task_id = connection.scalar(text("SELECT id FROM task_tasks"))
        data = delivery_snapshot.load(connection, task_id)
        contracts = generate_contracts(connection, [order_id], data["scopeTasks"], data["lines"])
        contract = contracts[order_id]
        # 系统子采购单号留在办理记录，合同表头使用出口合同号和业务 PO。
        assert contract["order_no"].startswith("EC-21-")
        assert contract["supplier"] == "供应商A"
        assert contract["container_no"] == "1836"
        with zipfile.ZipFile(BytesIO(contract["content"])) as archive:
            sheet = archive.read("xl/worksheets/sheet1.xml").decode()
            content_types = archive.read("[Content_Types].xml")
            assert (
                b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"'
                in content_types
            )
            assert b"/xl/drawings/drawing1.xml" not in content_types
        assert contract["order_no"] not in sheet
        assert "1731938969" not in sheet
        assert "223120260005227144" not in sheet
        book = load_workbook(BytesIO(contract["content"])).active
        assert [book[key].value for key in ("B3", "D3", "E3", "G3", "H3")] == [
            "YEX260827",
            "订单编号：",
            "POE20260622018",
            "签订日期：",
            "2026-06-22",
        ]
        assert book["B27"].value == book["G27"].value == "2026-06-22"
        assert (book["B7"].value, book["D7"].value) == ("2026-07-22", "星期三")
        assert book["B21"].value == book["A1"].value
        assert book["B22"].value == "上海市普陀区桃浦镇真南路 1199 弄-8 号楼（T8）-18 层"
        assert book["B23"].value == "陈慧莉" and book["B24"].value == "15121103364"
        assert not book["B22"].alignment.wrap_text and book.row_dimensions[22].height == 14.25
        assert book["B22"].font.sz == 9 and "B22:E22" in book.merged_cells
        assert book["F26"].value == "代表：" and not book["G26"].value
        assert "哑铃" in sheet
        assert ecommerce_contract_names(connection, [order_id]) == {order_id: "1836_供应商A.xlsx"}


def test_notification_attachment_uses_generated_contract(schema_engine):
    _approve(schema_engine, 22)
    with schema_engine.connect() as connection:
        order_id = _order_id(connection, 22)
        task_id = connection.scalar(text("SELECT id FROM task_tasks"))
        data = delivery_snapshot.load(connection, task_id)
        files, contents = delivery_snapshot.read_files(data, None, connection)
        assert files[0]["filename"] == "1836_供应商A.xlsx"
        assert files[0]["size"] == len(contents[0])
        assert contents[0][:2] == b"PK"
        assert (
            contents[0]
            == generate_contracts(connection, [order_id], data["scopeTasks"], data["lines"])[order_id][
                "content"
            ]
        )
    tasks = TaskService(schema_engine, SourceDirectory(schema_engine), invoice_files_reader=lambda *_: [])
    detail = tasks.detail(task_id)
    assert detail.reviewRows[0].financeStatusLabel == "已通过"
    assert f"子采购合同文件名：{files[0]['filename']}" in detail.notification.message
    assert detail.task.orderNumbers[0] not in detail.notification.message
    saved = NotificationService(schema_engine, tasks).save_draft(
        task_id, draft(message="手动编写的通知"), USER
    )
    assert saved.notification.message == "手动编写的通知"
    assert files[0]["filename"] in saved.notification.defaultMessage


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


def test_purchase_number_with_invalid_or_missing_date_keeps_signing_date_empty():
    assert signing_date("POE20260622018") == "2026-06-22"
    assert signing_date("POE20260230018") == ""
    assert signing_date("1731938969") == ""


@pytest.mark.parametrize(
    ("purchase_orders", "signed", "due", "weekday"),
    [
        (["POD20260928028"], "2026-09-28", "2026-10-28", "星期三"),
        (["PO20260131001", "POD20260131002"], "2026-01-31", "2026-02-28", "星期六"),
        (["PO20281231001"], "2028-12-31", "2029-01-31", "星期三"),
        (["PO20280131001"], "2028-01-31", "2028-02-29", "星期二"),
        (["PO20260928001", "PO20261012001"], "", "", ""),
        (["PO20260928001", "1731938969"], "", "", ""),
    ],
)
def test_contract_delivery_date_uses_unique_signing_day(purchase_orders, signed, due, weekday):
    fields = view(
        {"customs_title": "采购抬头乙", "order_no": "EC-1-2", "ns_internal_id": "ecom-supplier:1-2"},
        [
            dict(
                source_po=po, declaration_name="挡风板", unit="个", quantity="1", amount="10", unit_price="10"
            )
            for po in purchase_orders
        ],
        "1836",
    )
    assert (fields["trandate"], fields["duedate"], fields["week"]) == (signed, due, weekday)
    assert fields["company"] == "采购抬头乙" and fields["buyerContact"] == "陈慧莉"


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
