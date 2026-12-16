"""按马帮自定义单号绑定当次 NS 查询。禁止用本地 EC 号冒充 NS 子采购 ID。"""

from decimal import Decimal

from backend.core.errors import ApiError
from backend.core.names import normalize_name

from .plan_policy import candidates, validate_plan


def require_account(task, account):
    if task["business_line"] == "ecommerce":
        if not account or task["ns_account"].lower().replace("_", "-") != account.lower().replace("_", "-"):
            raise ApiError(409, "电商回写账套与当前 NS 连接不一致")


def resolve(task, result, account):
    """保留原审核快照，另建本次校验用的真实 NS 身份。"""
    if not result:
        raise ApiError(409, "缺少账单查询结果，请重新查询")
    vendor = result.get("vendor")
    if not vendor or (task["vendor_id"] and task["vendor_id"] != vendor["id"]):
        raise ApiError(409, "NS 电商供应商不存在或已变化")
    resolved = {**task, "ns_account": result["account"], "vendor_id": vendor["id"]}
    require_account(resolved, account)
    if task["ns_account"]:
        require_account(task, account)
    orders = {order.get("number"): order for order in result["purchaseOrders"]}
    if len(orders) != len(result["purchaseOrders"]) or None in orders:
        raise ApiError(409, "NS 母采购单号缺失或不唯一")
    sources = {}
    for key, source in task["snapshot"]["sources"].items():
        order = orders.get(source["parent_number"])
        if not order or source["vendor_name_normalized"] != normalize_name(vendor["name"]):
            raise ApiError(409, "NS 母采购单或供应商与物流原 PO 不一致")
        title = order.get("subsidiaryName", "").rsplit(":", 1)[-1].strip()
        if not title or normalize_name(title) != source["company_name_normalized"]:
            raise ApiError(409, "NS 母采购单子公司与电商采购抬头不一致或缺失")
        sources[key] = {
            **source,
            "parent_id": order["id"],
            "vendor_id": vendor["id"],
            "currency_id": order["currencyId"],
            "company_ns_id": "subsidiary:" + order["subsidiaryId"],
        }
    resolved["snapshot"] = {**task["snapshot"], "sources": sources}
    candidates(resolved, result)
    return resolved


def ecommerce_targets(resolved, result):
    """仅当每张原 PO 都唯一对应一张账单时自动分配。"""
    bills = {}
    for order in result["purchaseOrders"]:
        if len(order["bills"]) != 1:
            return None
        bills[order["id"]] = order["bills"][0]["billId"]
    snapshot = resolved["snapshot"]
    targets = []
    for row in snapshot["allocations"]:
        source = snapshot["sources"][str(row["purchase_line_id"])]
        targets.append(
            {
                "allocationId": str(row["id"]),
                "billId": bills[source["parent_id"]],
                "amount": format(Decimal(row["amount"]), ".2f"),
            }
        )
    return validate_plan(resolved, result, targets)
