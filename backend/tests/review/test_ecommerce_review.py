"""核对海关审核真实生成的电商子采购，覆盖来源映射、留档与查询范围。"""

from decimal import Decimal

import pytest
from backend.core.errors import ApiError
from backend.modules.review.dto.ecommerce_review_dto import EcommerceReviewQuery
from backend.modules.review.mapper.ecommerce_contract_mapper import contract_group, contract_groups
from backend.modules.review.policy.purchase_display_policy import group_ecommerce_purchases
from backend.modules.review.service.ecommerce_review_service import EcommerceReviewService
from backend.modules.source.entity import logistics_declarations, purchase_order_lines
from backend.modules.task.dto.ecommerce_contract_dto import ContractScope
from backend.modules.task.public import review_contracts
from backend.modules.task.service.ecommerce_contract_service import EcommerceContractService
from backend.tests.review.test_ecommerce_task_recovery import approval_case, setup_case
from backend.tests.review.test_logistics_customs_match import SCOPE, insert_source, row
from backend.tests.test_schema_baseline import schema_engine as schema_engine
from sqlalchemy import select, update


def test_read_generated_purchases_and_pending_declarations(schema_engine):
    reader = EcommerceReviewService(schema_engine, SCOPE, review_contracts)
    _, approvals, request = setup_case(schema_engine)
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
    assert page.counts.model_dump() == {"all": 2, "generated": 1, "pending": 1}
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
    assert len({line.contract.taskId for line in declaration.purchases}) == 2
    assert all(line.contract.filename.endswith(".xlsx") for line in declaration.purchases)
    assert not detail.unlinked and not detail.notice
    assert not reader.detail(2).lines[0].purchases
    for hidden in (3, 4, 99):
        with pytest.raises(ApiError) as err:
            reader.detail(hidden)
        assert err.value.status == 404


def test_unknown_packing_line_and_changed_version_are_not_paired(schema_engine):
    _, approvals, request = setup_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    reader = EcommerceReviewService(schema_engine, SCOPE, review_contracts)
    with schema_engine.begin() as connection:
        connection.execute(
            update(purchase_order_lines)
            .where(purchase_order_lines.c.source_line_key == "pack-2")
            .values(source_line_key="another-packing-line")
        )
    detail = reader.detail(1)
    assert [row.packingLineId for row in detail.lines[0].purchases] == ["pack-1"]
    assert [row.packingLineId for row in detail.unlinked] == ["another-packing-line"]
    with schema_engine.begin() as connection:
        connection.execute(update(logistics_declarations).values(content_sha256="c" * 64))
    detail = reader.detail(1)
    assert len(detail.unlinked) == 2 and not detail.lines[0].purchases
    assert "当前报关版本缺少有效海关审核" in detail.notice


def test_merge_generated_lines_preserves_source_amounts_and_packing_ids(schema_engine):
    item = row(1, "哑铃", "套", "300", "2832.90")
    item["sources"] = [
        {
            "packingLineId": f"pack-{index}",
            "purchaseOrderNo": f"PO20261211{index}",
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
    with schema_engine.begin() as connection:
        insert_source(connection, 1, rows=[item])
    _, approvals, request = approval_case(schema_engine)
    assert approvals.approve_batch(request, "admin").approved
    reader = EcommerceReviewService(schema_engine, SCOPE, review_contracts)
    (group,) = reader.detail(1).lines[0].purchases
    assert (group.quantity, group.amount, group.unitPrice) == ("300", "3400.05", "11.33")
    assert group.contract.number == "1" and group.contract.lineNos == ["1"]
    preview = EcommerceContractService(schema_engine).preview(
        int(group.contract.taskId), int(group.contract.orderId), ContractScope()
    )
    assert preview.filename == group.contract.filename
    assert [cell.text for cell in preview.rows[4]][4:] == [
        group.quantity,
        group.unit,
        group.unitPrice,
        group.amount,
    ]
    assert group.itemCode == "多种" and not group.packingLineId
    assert [(line.packingLineId, line.itemCode, line.amount) for line in group.members] == [
        ("pack-1", "SKU-1", "1000"),
        ("pack-2", "SKU-2", "2400.05"),
    ]
    assert reader.listing(EcommerceReviewQuery()).items[0].purchaseLineCount == 2
    with schema_engine.connect() as connection:
        from backend.modules.task.dao import task_dao

        task = task_dao.get(connection, int(group.contract.taskId))
        assert not review_contracts(
            connection,
            task["customs_approval_id"],
            1,
            SCOPE,
            {int(group.contract.orderId): {int(group.members[0].id)}},
        )
    with schema_engine.begin() as connection:
        connection.execute(update(logistics_declarations).values(content_sha256="c" * 64))
    detail = reader.detail(1)
    assert len(detail.unlinked) == 2 and not detail.lines[0].purchases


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
    groups = contract_groups(linked, {7: {"taskId": "44", "filename": "合同.xlsx", "items": [item]}})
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
            supplier="甲",
            packingLineId=str(i),
        )
        for i in (1, 2)
    }
    first, second = [contract_group(*groups[i][0], originals) for i in range(2)]
    assert first.contract == second.contract and first.contract.lineNos == ["03", "05"]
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
    (merged, members), *single = group_ecommerce_purchases(rows)
    assert merged["order_no"] == "PO1、PO2" and members == rows[:2]
    assert merged["quantity"] == 3 and merged["amount"] == Decimal("20.02")
    assert single == [(line, []) for line in rows[2:]]
    ((incomplete, _),) = group_ecommerce_purchases([first, dict(first, id=2, amount=None)])
    assert incomplete["amount"] is None and incomplete["unit_price"] is None
