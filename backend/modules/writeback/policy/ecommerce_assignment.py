"""采购按合同内的原 PO 分配到账单，保留来源集合，不虚构商品行的结算先后。"""

from collections import defaultdict
from decimal import Decimal

from backend.core.errors import ApiError

from .ecommerce_policy import resolve
from .order_policy import order_groups, require_whole_orders
from .plan_policy import bill_usable
from .preview_policy import MAX_BILLS, money
from .registration_policy import require_clear_registration


def can_assign(roles):
    return bool({"admin", "purchase_manager", "purchaser"}.intersection(roles))


def eligible_bills(task, source):
    result = task.get("candidates") or {}
    for order in result.get("purchaseOrders", []):
        if order.get("number") != source["parent_number"] or order.get("status") != "FOUND":
            continue
        for bill in order["bills"]:
            if (
                bill["purchaseOrderId"] == order["id"]
                and bill["vendorId"] == order["vendorId"] == task["vendor_id"]
                and bill["currencyId"] == order["currencyId"]
                and bill["subsidiaryId"] == order["subsidiaryId"]
                and not bill["subPurchaseOrderId"]
                and bill_usable(bill)
                and Decimal(bill["availableInvoiceAmount"]) > 0
            ):
                yield bill


def require_capacity(task):
    """不同合同可能来自相同 PO，可收额度不能按合同重复计算。"""
    required = defaultdict(Decimal)
    available = {}
    for group in order_groups(task).values():
        source = group["source"]
        number = source["parent_number"]
        required[number] += group["amount"]
        if number not in available:
            available[number] = sum(
                (Decimal(b["availableInvoiceAmount"]) for b in eligible_bills(task, source)), Decimal(0)
            )
    for number, amount in required.items():
        if available[number] < amount:
            raise ApiError(
                409,
                f"母采购单 {number} 可用账单额度合计 {money(available[number])} 元，低于本次应分 {money(amount)} 元",
            )


def validate_splits(task, splits, account):
    if task["business_line"] != "ecommerce":
        raise ApiError(409, "外贸任务须按子采购单整单确认")
    result = task["candidates"]
    require_clear_registration(task, result)
    resolved = resolve(task, result, account)
    groups = order_groups(resolved)
    options = {
        key: {b["billId"]: b for b in eligible_bills(resolved, g["source"])} for key, g in groups.items()
    }
    seen, prepared = set(), []
    assigned, used = defaultdict(Decimal), defaultdict(Decimal)
    for item in splits:
        key, bill_id = item["orderKey"], item["billId"]
        bill = options.get(key, {}).get(bill_id)
        if not bill:
            raise ApiError(409, "请选择当前原 PO 下可用的供应商账单")
        if (key, bill_id) in seen:
            raise ApiError(422, "同一子采购单的同一原 PO 下不能重复选择账单")
        seen.add((key, bill_id))
        amount = Decimal(item["amount"])
        if amount <= 0 or amount != amount.quantize(Decimal("0.01")):
            raise ApiError(422, "分配金额必须为正数且精确到分")
        assigned[key] += amount
        used[bill_id] += amount
        if used[bill_id] > Decimal(bill["availableInvoiceAmount"]):
            raise ApiError(
                409, f"账单 {bill['billNumber']} 本次合计超过可收发票额度 {bill['availableInvoiceAmount']} 元"
            )
        prepared.append(
            {
                "orderKey": key,
                "purchaseOrderId": bill["purchaseOrderId"],
                "billId": bill_id,
                "amount": money(amount),
            }
        )
    if len(used) > MAX_BILLS:
        raise ApiError(422, f"一张发票最多选择 {MAX_BILLS} 张账单")
    for key, group in groups.items():
        if assigned[key] != group["amount"]:
            number = group["source"]["parent_number"]
            raise ApiError(
                422,
                f"母采购单 {number} 本次应分 {money(group['amount'])} 元，已分 {money(assigned[key])} 元，请核对分配金额",
            )
    if sum(assigned.values(), Decimal(0)) != Decimal(task["snapshot"]["invoice"]["amount_including_tax"]):
        raise ApiError(409, "账单分配合计与发票含税金额不一致")
    return prepared


def require_frozen_targets(task, body, account):
    if "billSplits" not in body:
        require_whole_orders(task, body["allocations"])
        return
    checked = validate_splits(task, body["billSplits"], account)
    if checked != body["billSplits"] or body["approvalFingerprint"] != task["fingerprint"]:
        raise ApiError(409, "电商分配方案与当前审核不一致，请重新查询账单")
