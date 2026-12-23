"""核对海关审核真实生成的电商子采购，覆盖来源映射、留档与查询范围。"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from backend.core.errors import ApiError
from backend.modules.review.dto.ecommerce_review_dto import EcommerceReviewQuery
from backend.modules.review.entity.ecommerce_finance import finance_approvals
from backend.modules.review.mapper.ecommerce_contract_mapper import contract_group, contract_groups
from backend.modules.review.policy.purchase_display_policy import group_ecommerce_purchases
from backend.modules.review.service.review_query_service import month_bounds_utc
from backend.modules.source.entity import logistics_declarations, purchase_order_lines
from backend.modules.task.dto.ecommerce_contract_dto import ContractScope
from backend.modules.task.entity import task_lines
from backend.modules.task.service.ecommerce_contract_service import EcommerceContractService
from backend.tests.review.test_ecommerce_task_recovery import (
    NUMBER,
    approval_case,
    approve_finance,
    finance_service,
    setup_case,
)
from backend.tests.review.test_logistics_customs_match import insert_source, row
from backend.tests.test_customs_receipts import _import
from backend.tests.test_customs_receipts import row as receipt_row
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import select, update


def test_read_generated_purchases_and_pending_declarations(schema_engine):
    _, approvals, request = setup_case(schema_engine)
    reader = finance_service(approvals)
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
    assert (page.counts.all, page.counts.generated, page.counts.pending) == (2, 1, 1)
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
        ("pack-1", "150", "1500.00", "CNY"),
        ("pack-2", "150", "1500.00", "CNY"),
    ]
    assert len({line.contract.orderId for line in declaration.purchases}) == 2
    assert all(line.contract.filename.endswith(".xlsx") for line in declaration.purchases)
    assert [line.purchaseOrderNos for line in declaration.purchases] == [["PO20261211"], ["PO20261211"]]
    assert not detail.unlinked and not detail.notice
    assert not reader.detail(2).lines
    with schema_engine.begin() as connection:
        connection.execute(
            update(logistics_declarations).where(logistics_declarations.c.id == 2).values(container_no="1895")
        )
    assert [row.id for row in reader.listing(EcommerceReviewQuery(containerNo="895")).items] == ["2"]
    assert reader.listing(EcommerceReviewQuery(containerNo="1836，1895")).total == 2
    assert reader.listing(EcommerceReviewQuery(containerNo=NUMBER)).total == 0
    assert reader.listing(EcommerceReviewQuery(containerNo="1895", documentNo=NUMBER)).total == 0
    for hidden in (3, 4, 99):
        with pytest.raises(ApiError) as err:
            reader.detail(hidden)
        assert err.value.status == 404


def test_unlinked_declaration_item_is_skipped_in_purchase_review_and_tasks(schema_engine):
    sourced = row("02", "哑铃", "套", "3", "30")
    sourced["sources"] = [
        {
            "packingLineId": "pack-2",
            "purchaseOrderNo": "PO20261211",
            "customOrderNo": "PO20261211",
            "supplier": "电商供应商",
            "unit": "套",
            "quantity": "3",
            "allocatedQuantity": "3",
            "taxIncludedUnitPrice": "12",
            "taxIncludedAmount": "36",
        }
    ]
    with schema_engine.begin() as connection:
        insert_source(connection, 1, rows=[row("01", "纸箱", "个", "1", "5"), sourced])
    _, approvals, request = approval_case(
        schema_engine,
        [
            receipt_row(NUMBER, "01", "纸箱", "个", 1, total="5"),
            receipt_row(NUMBER, "02", "哑铃", "套", 3, total="30"),
        ],
    )
    reader = finance_service(approvals)
    assert reader.listing(EcommerceReviewQuery(status="auto")).total == 1
    request = request.model_copy(update={"method": "auto"})
    assert approvals.approve_batch(request, "admin").approved
    (line,) = reader.detail(1).lines
    assert (line.id, line.lineNo) == ("2", "02")
    (purchase,) = line.purchases
    assert (purchase.packingLineId, purchase.purchaseOrderNos, purchase.amount) == (
        "pack-2",
        ["PO20261211"],
        "36.00",
    )
    approve_finance(approvals)
    (summary,) = reader.listing(EcommerceReviewQuery(status="task_created")).items
    assert len(summary.approvalProgress.taskIds) == 1
    with schema_engine.connect() as connection:
        saved = connection.scalar(select(logistics_declarations.c.snapshot))
        assert [line["sequence"] for line in saved["rows"]] == ["01", "02"]
        frozen = connection.execute(
            select(task_lines.c.expected_quantity, task_lines.c.expected_amount)
        ).one()
        assert frozen == (Decimal("3"), Decimal("36"))


def test_review_status_counts_and_filters_follow_customs_then_finance(schema_engine):
    receipts, approvals, request = setup_case(schema_engine)
    reader = finance_service(approvals)
    other = "223120260005227145"
    with schema_engine.begin() as connection:
        insert_source(connection, 2, declaration_no=other)
        for index in range(3, 13):
            insert_source(connection, index, declaration_no=f"223120260005227{index + 145:03d}")
    _import(receipts, [receipt_row(other, "01", "哑铃", "个", 300, total="2832.90")])

    def select_status(status):
        return reader.listing(EcommerceReviewQuery(status=status, pageSize=10))

    first_page = select_status("all")
    assert first_page.total == 12 and all(item.id != "1" for item in first_page.items)
    assert first_page.counts.waiting_review == 12 and first_page.counts.auto == 1
    assert [item.id for item in select_status("auto").items] == ["1"]
    assert select_status("auto").counts == first_page.counts
    assert [item.id for item in select_status("unit_mismatch").items] == ["2"]
    assert [item.id for item in select_status("anomaly").items] == ["2"]

    assert approvals.approve_batch(request, "admin").approved
    assert not select_status("auto").items
    assert [item.id for item in select_status("generated").items] == ["1"]
    assert [item.id for item in select_status("customs_approved").items] == ["1"]
    assert [item.id for item in select_status("waiting_finance").items] == ["1"]
    assert not select_status("task_created").items

    approve_finance(approvals)
    assert [item.id for item in select_status("task_created").items] == ["1"]
    assert not select_status("waiting_finance").items
    start, _ = month_bounds_utc(datetime.now(UTC))
    with schema_engine.begin() as connection:
        connection.execute(update(finance_approvals).values(approved_at=start))
    assert [item.id for item in select_status("approved_this_month").items] == ["1"]
    with schema_engine.begin() as connection:
        connection.execute(update(finance_approvals).values(approved_at=start - timedelta(microseconds=1)))
    assert not select_status("approved_this_month").items
    assert reader.listing(EcommerceReviewQuery(documentNo=NUMBER)).counts.finance_approved == 1
    assert reader.listing(EcommerceReviewQuery(documentNo=other)).counts.finance_approved == 0

    with schema_engine.begin() as connection:
        connection.execute(update(purchase_order_lines).values(amount=Decimal("1")))
    assert [item.id for item in select_status("anomaly").items] == ["2", "1"]
    assert not select_status("finance_approved").items
    assert not select_status("task_created").items
    assert select_status("customs_approved").items[0].approvalProgress.finance.status == "changed"


def test_unknown_packing_line_and_changed_version_are_not_paired(schema_engine):
    _, approvals, request = setup_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    reader = finance_service(approvals)
    with schema_engine.begin() as connection:
        connection.execute(
            update(purchase_order_lines)
            .where(purchase_order_lines.c.source_line_key == "pack-2")
            .values(source_line_key="another-packing-line")
        )
    detail = reader.detail(1)
    assert [row.packingLineId for row in detail.lines[0].purchases] == ["pack-1"]
    assert [row.packingLineId for row in detail.unlinked] == ["another-packing-line"]
    assert not detail.unlinked[0].purchaseOrderNos
    with schema_engine.begin() as connection:
        connection.execute(update(logistics_declarations).values(content_sha256="c" * 64))
    detail = reader.detail(1)
    assert len(detail.unlinked) == 2 and not detail.lines[0].purchases
    assert "当前报关版本缺少有效海关审核" in detail.notice


def test_generated_lines_split_by_po_and_leave_contract_totals_unchanged(schema_engine, monkeypatch):
    item = row(1, "哑铃", "套", "300", "2832.90")
    item["sources"] = [
        {
            "packingLineId": f"pack-{index}",
            "purchaseOrderNo": f"PO20261211{index}",
            "customOrderNo": f"PO20261211{index}",
            "supplier": "电商供应商",
            "skuCode": f"SKU-{index}",
            "unit": "套",
            "quantity": quantity,
            "allocatedQuantity": quantity,
            "taxIncludedUnitPrice": price,
            "taxIncludedAmount": amount,
        }
        for index, (quantity, price, amount) in enumerate(
            [("100", "10", "1000"), ("200", "12.00025", "2400.05")], 1
        )
    ]
    item["sources"][0]["customOrderNo"] = "POC2026121101"
    with schema_engine.begin() as connection:
        insert_source(connection, 1, rows=[item])
    _, approvals, request = approval_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    reader = finance_service(approvals)
    (declaration,) = reader.detail(1).lines
    first, second = declaration.purchases
    assert declaration.sku == "SKU-1、SKU-2"
    assert [
        (row.purchaseOrderNos, row.quantity, row.amount, row.unitPrice, row.itemCode, row.packingLineId)
        for row in (first, second)
    ] == [
        (["POC2026121101"], "100", "1000.00", "10.00", "SKU-1", "pack-1"),
        (["PO202612112"], "200", "2400.05", "12.00", "SKU-2", "pack-2"),
    ]
    assert first.id != second.id and first.contract == second.contract
    assert first.contract.number == "1" and first.contract.lineNos == ["1"]
    with monkeypatch.context() as patch:
        patch.setattr(
            "backend.modules.review.service.ecommerce_review_service.ecommerce_contract_rows",
            lambda *_: {},
        )
        fallback = reader.detail(1).lines[0].purchases
    assert [row.purchaseOrderNos for row in fallback] == [["POC2026121101"], ["PO202612112"]]
    assert all(row.contract is None for row in fallback)
    approve_finance(approvals)
    (task_id,) = reader.listing(EcommerceReviewQuery()).items[0].approvalProgress.taskIds
    preview = EcommerceContractService(schema_engine).preview(
        int(task_id), int(first.contract.orderId), ContractScope()
    )
    assert preview.filename == first.contract.filename
    assert [cell.text for cell in preview.rows[4]][4:] == ["300", "套", "11.33", "3400.05"]
    assert sum(Decimal(row.amount) for row in (first, second)) == Decimal("3400.05")
    assert reader.listing(EcommerceReviewQuery()).items[0].purchaseLineCount == 2
    with pytest.raises(ApiError) as err:
        EcommerceContractService(schema_engine).preview(
            int(task_id), int(first.contract.orderId) + 1, ContractScope()
        )
    assert err.value.status == 404
    with schema_engine.begin() as connection:
        connection.execute(update(logistics_declarations).values(content_sha256="c" * 64))
    detail = reader.detail(1)
    assert len(detail.unlinked) == 2 and not detail.lines[0].purchases and not detail.lines[0].sku


def test_shared_contract_item_shows_amount_once_and_references_both_declaration_lines():
    from backend.modules.review.vo.ecommerce_review_vo import EcommerceReviewPurchaseLine

    linked = {i: [{"purchase_order_id": 7, "id": i + 1}] for i in range(2)}
    item = dict(
        number="1",
        declareName="纸箱",
        specification="",
        quantity="30",
        unit="个",
        unitPrice="1.33",
        amount="40.00",
        sources=[{"id": "2", "lineNo": "05"}, {"id": "1", "lineNo": "03"}],
    )
    originals = {
        str(i): EcommerceReviewPurchaseLine(
            id=str(i),
            itemCode="",
            name="纸箱",
            model="",
            quantity=str(i * 10),
            unit="个",
            unitPrice=None,
            amount="20",
            currency="CNY",
            orderNo="EC-1-7",
            purchaseOrderNos=["PO20261211"],
            supplier="甲",
            packingLineId=str(i),
        )
        for i in (1, 2)
    }
    groups = contract_groups(linked, {7: {"filename": "合同.xlsx", "items": [item]}}, originals)
    first, second = [contract_group(*groups[i][0], originals) for i in range(2)]
    assert first.contract == second.contract and first.contract.lineNos == ["03", "05"]
    assert first.purchaseOrderNos == second.purchaseOrderNos == ["PO20261211"]
    assert first.amount == "40.00" and second.amount is None and second.quantity is None


def test_group_separates_supplier_name_unit_and_currency_and_keeps_legacy_orders():
    first = dict(
        id=1,
        supplier_id=1,
        supplier_name="同名供应商",
        declaration_name="纸箱",
        unit="个",
        currency="CNY",
        order_no="PO1",
        item_code="SKU",
        specification="",
        quantity=Decimal("1.5"),
        amount=Decimal("10.01"),
    )
    rows = [
        first,
        dict(first, id=2, order_no="PO2"),
        dict(first, id=3, supplier_id=2),
        dict(first, id=4, declaration_name="纸袋"),
        dict(first, id=5, unit="件"),
        dict(first, id=6, currency="USD"),
        dict(first, id=7, unit=""),
        dict(first, id=8, unit=""),
    ]
    pos = {str(row["id"]): "PO20261211" for row in rows}
    (merged, members), *single = group_ecommerce_purchases(rows, pos)
    assert merged["order_no"] == "PO1、PO2" and members == rows[:2]
    assert merged["item_code"] == "SKU"
    assert merged["quantity"] == 3 and merged["amount"] == Decimal("20.02")
    assert single == [(line, []) for line in rows[2:]]
    assert len(list(group_ecommerce_purchases(rows[:2], {"1": "PO1", "2": "PO2"}))) == 2
    assert len(list(group_ecommerce_purchases(rows[:2], {}))) == 2
    ((incomplete, _),) = group_ecommerce_purchases([first, dict(first, id=2, amount=None)], pos)
    assert incomplete["amount"] is None and incomplete["unit_price"] is None
