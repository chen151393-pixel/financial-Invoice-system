"""实时查询 NS 候选账单；不连接数据库，不生成分配或审核结论。"""

import re
from uuid import uuid4

from pydantic import ValidationError

from backend.core.errors import ApiError
from backend.integrations.netsuite.relation_sources import purchase_headers_by_number

from ..dto.vendor_bill_query import VendorBillQuery
from ..policy.vendor_bill_policy import REASONS, WARNINGS, describe_bill, validate_result
from ..vo.vendor_bill_query import NsBillResult, VendorBillResult


class VendorBillQueryService:
    def __init__(self, ns):
        self.ns = ns

    def query_ids(self, vendor_id, purchase_order_ids, invoice_number=None, *, ecommerce=False):
        return self.query(
            VendorBillQuery(
                vendorId=vendor_id, purchaseOrderIds=purchase_order_ids, invoiceNumber=invoice_number
            ),
            ecommerce=ecommerce,
        )

    def query_ecommerce(self, numbers, invoice_number):
        rows = purchase_headers_by_number(self.ns, numbers)
        parents, vendors = {}, set()
        for row in rows:
            number = row.get("tranid")
            parent, vendor = str(row.get("id")), str(row.get("supplierid"))
            if number not in numbers or number in parents or parent in parents.values():
                raise ApiError(409, "马帮自定义单号未唯一对应 NS 母采购单")
            if not all(re.fullmatch(r"[1-9][0-9]{0,19}", key) for key in (parent, vendor)):
                raise ApiError(409, "NS 母采购单或供应商内部 ID 缺失")
            parents[number] = parent
            vendors.add(vendor)
        missing = sorted(set(numbers) - parents.keys())
        if missing:
            raise ApiError(409, "未找到 NS 母采购单，请核对马帮自定义单号 " + "、".join(missing[:3]))
        if len(vendors) != 1:
            raise ApiError(409, "电商母采购单未对应同一 NS 供应商")
        result = self.query_ids(vendors.pop(), sorted(parents.values()), invoice_number, ecommerce=True)
        if any(parents.get(getattr(order, "number", None)) != order.id for order in result.purchaseOrders):
            raise ApiError(409, "NS 母采购单号或内部 ID 已变化，请重新核对")
        return result

    def query(self, criteria, *, ecommerce=False):
        data = self.ns.vendor_bill_query(criteria.model_dump(exclude_none=True))
        if isinstance(data, dict) and data.get("complete") is False:
            code = data.get("error", {}).get("code") if isinstance(data.get("error"), dict) else ""
            reason = {
                "QUERY_LIMIT": "账单查询超出单次范围或执行额度，请缩小范围后重查",
                "INVALID_REQUEST": "NS 账单查询参数契约不一致，请升级只读账单查询脚本后重新查询",
                "INVALID_RESULT": "NS 返回的账单或金额不完整，请核实脚本及数据",
            }.get(code, "NS 账单查询失败，请核对部署受众及查询权限")
            raise ApiError(502, reason)
        try:
            result = NsBillResult.model_validate(data)
            validate_result(result, criteria, self.ns.settings.account)
            return VendorBillResult.model_validate(
                {
                    **result.model_dump(),
                    "purchaseOrders": [
                        {
                            **order.model_dump(),
                            "bills": [describe_bill(bill, ecommerce=ecommerce) for bill in order.bills],
                            "reason": REASONS[order.status],
                        }
                        for order in result.purchaseOrders
                    ],
                    "queryId": str(uuid4()),
                    "reason": REASONS[result.status],
                    "warnings": WARNINGS,
                }
            )
        except (ValidationError, ValueError):
            raise ApiError(
                502,
                "NS 账单查询结果契约或完整性校验失败；同号登记核对须升级只读查询脚本后重查，未返回部分候选",
            ) from None
