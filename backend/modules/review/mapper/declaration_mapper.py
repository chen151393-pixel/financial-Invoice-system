"""source 报关单内容 → 财务核对展示；审核冻结行。纯转换，不查询数据库。"""

import hashlib
import json
from collections import defaultdict
from datetime import UTC
from decimal import ROUND_HALF_UP, Decimal

from backend.core.unit_labels import unit_label
from backend.modules.source.public import declared_unit_price

from ..policy.auto_review_policy import auto_review_reasons, margin_flags
from ..policy.margin_policy import (
    DEFAULT_UNIT_PRICE_TOLERANCE_CNY,
    DISPLAY_PRICE_SCALE,
    declared_margin,
)
from ..policy.purchase_display_policy import display_unit_price, group_purchase_lines
from ..policy.review_policy import CHANGED_WARNING, STATUS_LABELS
from ..public import ApprovedLine
from ..vo.review_vo import AutoReview, CustomsLine, Declaration, PurchaseLine, ReviewState


def text(value):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        # 只去掉数据库固定标度的尾零，保留全部有效小数，不经浮点。
        rendered = format(value, "f")
        return rendered.rstrip("0").rstrip(".") if "." in rendered else rendered
    return str(value)


def unique_text(values):
    return "、".join(dict.fromkeys(value for value in values if value))


def line_number(value, index):
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return index + 1


def line_bindings(content):
    """行级关联：子采购行 ID → 报关行 ID。"""
    targets = defaultdict(set)
    for link in content["links"]:
        if link["purchase_line_id"] and link["customs_line_id"]:
            targets[link["purchase_line_id"]].add(link["customs_line_id"])
    # 无明确份额的多行归属不能任选一条，也不能将整行金额重复计入多个报关行。
    return {identity: next(iter(values)) for identity, values in targets.items() if len(values) == 1}


def purchase_line(order, row, basis=None, unit_names=None, sales_order=None):
    price = display_unit_price(row["amount"], row["declared_quantity"])
    note = "数量、单位取子采购行的报关字段；单价 = 含税金额 / 报关数量，四舍五入保留两位小数。"
    note += (
        f"原采购数量 {text(row['quantity']) or '未提供'} {unit_label(row['unit'], unit_names) or '单位未提供'}，"
        f"原采购含税单价 {text(row['unit_price']) or '未提供'}。"
        "审核开票依据仍为原采购数量、单位与含税金额。"
    )
    if row["amount_status"] == "source_missing":
        note += "来源金额缺失，开票后只能人工按差异结束。"
    if not price:
        note += "金额或报关数量缺失，或报关数量非正数，无法计算单价。"
    return PurchaseLine(
        id=f"purchase-{row['id']}",
        name=text(row["declaration_name"] or row["item_name"]),
        model=text(row["specification"]),
        parent=text(order["parent_order_no"]),
        child=text(order["order_no"]),
        supplier=text(order["supplier_name"]),
        quantity=text(row["declared_quantity"]),
        unit=unit_label(row["declared_unit"], unit_names),
        price=price,
        purchaseQuantity=text(row["quantity"]),
        purchaseUnit=unit_label(row["unit"], unit_names),
        amount=text(row["amount"]),
        currency=text(basis["currency"] if basis and basis["allowed"] else order["currency"]),
        salesOrderExchangeRate=text((sales_order or {}).get("exchange_rate")),
        scope="declared",
        note=note,
    )


def review_state(state, active_review, allowed, reason):
    reviewed_at = (
        active_review["approved_at"].replace(tzinfo=UTC, microsecond=0).isoformat() if active_review else None
    )
    return ReviewState(
        status=state,
        label=STATUS_LABELS[state],
        allowed=allowed,
        reason=reason,
        revision=active_review["revision"] if active_review else None,
        reviewedAt=reviewed_at,
        reviewedBy=active_review["approved_by"] if active_review else None,
        note=(active_review or {}).get("note") or "",
    )


def margin_fields(margin):
    purchase = margin["purchase"]
    return {
        "margin": f"{margin['margin']}%" if margin["margin"] is not None else "",
        "grossMargin": f"{margin['gross_margin']}%" if margin["gross_margin"] is not None else "",
        "marginStatus": margin["status"],
        "marginNote": margin["note"],
        # 页面美元价直接从原值舍入到三位，避免先六位再三位造成二次舍入。
        # 人民币原价保留六位追溯，异常容差仍按未舍入的人民币差额判断。
        "declaredUnitPriceCny": text(margin["declared"].quantize(Decimal("0.000001")))
        if margin["declared"] is not None
        else "",
        "purchaseUnitPriceUsd": text(purchase["usd"].quantize(DISPLAY_PRICE_SCALE, rounding=ROUND_HALF_UP))
        if purchase["usd"] is not None
        else "",
        "declaredUnitPriceUsd": text(
            margin["declared_usd"].quantize(DISPLAY_PRICE_SCALE, rounding=ROUND_HALF_UP)
        )
        if margin["declared_usd"] is not None
        else "",
        "purchasePriceNote": purchase["note"],
        "purchaseOrderQuantity": text(purchase["quantity"]),
        "originalUnitPriceCny": text(margin["original"].quantize(Decimal("0.000001")))
        if margin["original"] is not None
        else "",
    }


def declaration(
    content,
    state,
    changed,
    active_review,
    allowed,
    reason,
    tolerance=DEFAULT_UNIT_PRICE_TOLERANCE_CNY,
):
    head = content["declaration"]
    orders = {order["id"]: order for order in content["orders"]}
    bound = line_bindings(content)
    by_customs = defaultdict(list)
    rows_by_customs = defaultdict(list)
    for row in content["purchase_lines"]:
        rows_by_customs[bound.get(row["id"])].append(row)
        order = orders[row["purchase_order_id"]]
        line = purchase_line(
            order,
            row,
            content.get("bases", {}).get(row["id"]),
            content.get("unit_names"),
            sales_order=content.get("sales_orders", {}).get(order.get("sales_order_id")),
        )
        by_customs[bound.get(row["id"])].append(line)
    margins = {
        row["id"]: declared_margin(
            row,
            rows_by_customs[row["id"]],
            orders,
            content.get("sales_orders", {}),
            unit_names=content.get("unit_names"),
            tolerance=tolerance,
            bases=content.get("bases"),
        )
        for row in content["customs_lines"]
    }
    prices = {row["id"]: declared_unit_price(row) for row in content["customs_lines"]}
    unlinked = by_customs[None]
    reasons = auto_review_reasons(
        state,
        changed,
        len(unlinked),
        content["purchase_lines"],
        all(
            (content.get("bases", {}).get(row["id"]) or {}).get("allowed")
            or orders[row["purchase_order_id"]]["currency"]
            for row in content["purchase_lines"]
        ),
        list(margins.values()),
    )
    customs_lines = [
        CustomsLine(
            id=f"customs-{row['id']}",
            parent=text(row.get("parent_order_no")),
            originPlace=text(row["origin_place"]),
            lineNo=line_number(row["line_no"], index),
            name=text(row["declaration_name"]),
            model=text(row["specification"]),
            quantity=text(row["declared_quantity"]),
            unit=unit_label(row["declared_unit"], content.get("unit_names")),
            # 与报关数量、报关单位配套的申报单价，和申报幅度使用同一口径；NS 未填时为试算值并标注。
            price=text(prices[row["id"]][0]),
            priceEstimated=prices[row["id"]][1],
            originalQuantity=text(row["quantity"]),
            originalPrice=text(
                margins[row["id"]]["purchase"]["usd"].quantize(DISPLAY_PRICE_SCALE, rounding=ROUND_HALF_UP)
            )
            if margins[row["id"]]["purchase"]["usd"] is not None
            else "",
            amount=text(row["amount"]),
            currency=text(row["currency"]),
            originalPriceUnit=margins[row["id"]]["purchase"]["unit"],
            declaredPriceUnit=unit_label(row["declared_unit"], content.get("unit_names")),
            purchaseCount=len(by_customs[row["id"]]),
            purchaseLines=group_purchase_lines([line.model_dump() for line in by_customs[row["id"]]]),
            **margin_fields(margins[row["id"]]),
        )
        for index, row in enumerate(content["customs_lines"])
    ]
    return Declaration(
        purchaseOrderNumbers=list(dict.fromkeys(o["order_no"] for o in content["orders"] if o["order_no"])),
        id=str(head["id"]),
        currencyEvidenceSummary=_currency_evidence(content, orders),
        currencyChecks=[
            {
                "purchaseOrderId": str(o["id"]),
                "orderNumber": o["order_no"] or "",
                "currency": o["currency"] or "",
                "allowed": not o["currency"] and o["parent_relation_status"] != "unknown",
                "reason": o["currency_issue"] or "币种取自母采购单，无需人工填写",
            }
            for o in content["orders"]
            if not o["currency"]
        ],
        contentSha256=head["content_sha256"] or "",
        account=head["ns_account"],
        recordNumber=text(head["record_no"]),
        declaration=text(head["declaration_no"]),
        pl=unique_text(
            [text(row["pl_no"]) for row in content["customs_lines"]]
            + [text(order["pl_no"]) for order in content["orders"]]
        ),
        company=unique_text(text(row["company_name"]) for row in content["customs_lines"]),
        salesOrders=unique_text(text(row["sales_order_no"]) for row in content["customs_lines"]),
        customsCount=len(customs_lines),
        purchaseCount=len(content["purchase_lines"]),
        customsLines=customs_lines,
        unlinkedLines=group_purchase_lines([line.model_dump() for line in unlinked]),
        **margin_flags(margins.values()),
        autoReview=AutoReview(eligible=not reasons, reasons=reasons),
        warnings=[CHANGED_WARNING] if changed else [],
        review=review_state(state, active_review, allowed, reason),
    )


def line_digest(order, row):
    fields = {
        "order": order["ns_internal_id"],
        "line": row["source_line_key"],
        "quantity": text(row["quantity"]),
        "unit": text(row["unit"]),
        "amount": text(row["amount"]),
        "currency": text(order["currency"]),
    }
    encoded = json.dumps(fields, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def review_lines(content):
    """审核冻结范围：有效关联子采购单的全部有效明细（开票口径）。"""
    orders = {order["id"]: order for order in content["orders"]}
    bound = line_bindings(content)
    rows = []
    for row in content["purchase_lines"]:
        order = orders[row["purchase_order_id"]]
        rows.append(
            {
                "purchase_order_id": order["id"],
                "purchase_line_id": row["id"],
                "customs_line_id": bound.get(row["id"]),
                "supplier_id": order["supplier_id"],
                "company_id": order["company_id"],
                "order_no": order["order_no"],
                "item_name": row["declaration_name"] or row["item_name"],
                "specification": row["specification"],
                "currency": order["currency"],
                "quantity": row["quantity"],
                "unit": row["unit"],
                "amount": row["amount"],
                "line_sha256": line_digest(order, row),
            }
        )
    return rows


def approved_lines(rows, ids):
    return tuple(
        ApprovedLine(
            review_line_id=line_id,
            purchase_basis_id=row.get("purchase_basis_id"),
            purchase_order_id=row["purchase_order_id"],
            purchase_line_id=row["purchase_line_id"],
            supplier_id=row["supplier_id"],
            company_id=row["company_id"],
            order_no=row["order_no"],
            currency=row["currency"],
            quantity=row["quantity"],
            unit=row["unit"],
            amount=row["amount"],
        )
        for row, line_id in zip(rows, ids)
    )


def _currency_evidence(content, orders):
    return list(
        dict.fromkeys(
            f"{orders[b['purchase_order_id']]['order_no']}：{b['currency']}，证据 {b['currency_evidence']['reference']}；{b['currency_evidence']['note']}"
            for b in content.get("bases", {}).values()
            if b["allowed"] and b["currency_source"] == "manual_verified"
        )
    )
