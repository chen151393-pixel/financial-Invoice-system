"""采购按合同内的原 PO 分配到账单，保留来源集合，不虚构商品行的结算先后。"""

from collections import defaultdict
from decimal import Decimal

from backend.core.errors import ApiError
from pydantic import ValidationError

from ..dto.task_dto import BillSplit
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


def allocation_progress(task, splits):
    """草稿和最终确认共用原 PO 额度及金额核算。输入中的空金额仅用于草稿。"""
    groups = order_groups(task)
    options = {k: {b["billId"]: b for b in eligible_bills(task, g["source"])} for k, g in groups.items()}
    entries = defaultdict(dict)
    for item in splits:
        key, bill_id = item["orderKey"], item["billId"]
        if bill_id not in options.get(key, {}):
            raise ApiError(409, "请选择当前原 PO 下可用的供应商账单")
        if bill_id in entries[key]:
            raise ApiError(422, "同一子采购单的同一原 PO 下不能重复选择账单")
        entries[key][bill_id] = item["amount"]

    used, prepared, rows = defaultdict(Decimal), [], []
    for key, group in groups.items():
        number = group["source"]["parent_number"]
        expected = group["amount"]
        auto = next(iter(options[key])) if len(options[key]) == 1 else None
        if auto and not entries[key]:
            entries[key][auto] = money(expected)
        assigned, issue = Decimal(0), ""
        for bill_id, raw in entries[key].items():
            bill = options[key][bill_id]
            try:
                amount = Decimal(BillSplit(orderKey=key, billId=bill_id, amount=raw).amount)
            except ValidationError:
                issue = "请输入有效金额，最多保留两位小数"
                continue
            if amount <= 0:
                issue = "分配金额必须为正数"
                continue
            assigned += amount
            used[bill_id] += amount
            if used[bill_id] > Decimal(bill["availableInvoiceAmount"]):
                issue = (
                    f"账单 {bill['billNumber']} 本次合计超过可收发票额度 {bill['availableInvoiceAmount']} 元"
                )
            prepared.append(
                {
                    "orderKey": key,
                    "purchaseOrderId": bill["purchaseOrderId"],
                    "billId": bill_id,
                    "amount": money(amount),
                }
            )
        remaining = expected - assigned
        if remaining < 0 and not issue:
            issue = f"超出应分金额 {money(-remaining)} 元"
        rows.append(
            {
                "orderKey": key,
                "parentOrderNo": number,
                "automaticBillId": auto,
                "amount": money(expected),
                "assigned": money(assigned),
                "remaining": money(remaining),
                "reason": issue,
                "status": "金额有误"
                if issue
                else "待分配"
                if remaining
                else "自动匹配"
                if auto
                else "已完成",
            }
        )
    reason = ""
    if len(used) > MAX_BILLS:
        reason = f"一张发票最多选择 {MAX_BILLS} 张账单"
    for row in rows:
        if not reason and (row["reason"] or Decimal(row["remaining"])):
            detail = row["reason"] or f"本次应分 {row['amount']} 元，已分 {row['assigned']} 元"
            reason = f"母采购单 {row['parentOrderNo']} {detail}"
    if not reason and sum(used.values(), Decimal(0)) != Decimal(
        task["snapshot"]["invoice"]["amount_including_tax"]
    ):
        reason = "账单分配合计与发票含税金额不一致"
    return {"groups": rows, "allowed": not reason, "reason": reason}, prepared


def validate_splits(task, splits, account):
    if task["business_line"] != "ecommerce":
        raise ApiError(409, "外贸任务须按子采购单整单确认")
    result = task["candidates"]
    require_clear_registration(task, result)
    resolved = resolve(task, result, account)
    progress, prepared = allocation_progress(resolved, splits)
    if not progress["allowed"]:
        raise ApiError(422, progress["reason"])
    return prepared


def require_frozen_targets(task, body, account):
    if "billSplits" not in body:
        require_whole_orders(task, body["allocations"])
        return
    checked = validate_splits(task, body["billSplits"], account)

    # 历史方案可按勾选顺序保存，不能因展示顺序变化使其失效。
    def sort_key(row):
        return row["orderKey"], row["billId"]

    if (
        sorted(checked, key=sort_key) != sorted(body["billSplits"], key=sort_key)
        or body["approvalFingerprint"] != task["fingerprint"]
    ):
        raise ApiError(409, "电商分配方案与当前审核不一致，请重新查询账单")
