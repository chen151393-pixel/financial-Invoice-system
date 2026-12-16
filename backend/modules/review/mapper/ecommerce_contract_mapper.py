"""按合同来源追溯报关项，并按原采购单生成核对行。"""

from collections import defaultdict

from ..policy.purchase_display_policy import contract_subtotal, format_skus
from ..vo.ecommerce_review_vo import EcommerceContractRef, EcommerceReviewPurchaseGroup


def purchase_order_numbers(lines):
    return list(dict.fromkeys(number for line in lines for number in line.purchaseOrderNos))


def _items_by_po(item, originals):
    by_po = defaultdict(list)
    for source in item["sources"]:
        line_id = source["id"]
        numbers = originals[line_id].purchaseOrderNos
        # 缺少采购单号时逐行呈现，避免把未知来源合并。
        key = ("po", numbers[0]) if numbers else ("line", line_id)
        by_po[key].append(source)
    if len(by_po) == 1:
        yield item
        return
    for sources in by_po.values():
        yield {**item, **contract_subtotal(sources), "sources": sources}


def contract_groups(linked, contracts, originals):
    positions = {}
    for index, rows in linked.items():
        for row in rows:
            positions[(row["purchase_order_id"], str(row["id"]))] = index
    result = defaultdict(list)
    for order_id, contract in contracts.items():
        for item in (part for line in contract["items"] for part in _items_by_po(line, originals)):
            sources = item["sources"]
            indices = sorted({positions[order_id, source["id"]] for source in sources})
            numbers = {positions[order_id, source["id"]]: source["lineNo"] for source in sources}
            ref = EcommerceContractRef(
                orderId=str(order_id),
                filename=contract["filename"],
                number=item["number"],
                lineNos=[numbers[index] for index in indices],
            )
            for index in indices:
                result[index].append((ref, item, index == indices[0]))
    return result


def contract_group(ref, item, primary, originals):
    members = [originals[source["id"]] for source in item["sources"]]
    first = members[0]
    return EcommerceReviewPurchaseGroup(
        id=first.id if len(members) == 1 else f"contract-{ref.orderId}-{ref.number}-{first.id}",
        orderNo=first.orderNo,
        purchaseOrderNos=purchase_order_numbers(members),
        supplier=first.supplier,
        packingLineId=first.packingLineId if len(members) == 1 else "",
        itemCode=format_skus(row.itemCode for row in members),
        name=item["declareName"],
        model=item["specification"],
        quantity=item["quantity"] if primary else None,
        unit=item["unit"],
        unitPrice=item["unitPrice"] if primary else None,
        amount=item["amount"] if primary else None,
        currency=first.currency,
        members=members if len(members) > 1 else [],
        contract=ref,
    )
