"""核对电商报关行与已经生成的子采购行。"""

from collections import defaultdict
from decimal import Decimal, InvalidOperation

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.search_terms import search_terms
from backend.modules.source.public import ecommerce_review_detail, ecommerce_review_listing

from ..dao import customs_approval_dao, customs_receipt_dao
from ..mapper.ecommerce_contract_mapper import contract_group, contract_groups
from ..policy.purchase_display_policy import group_ecommerce_purchases
from ..vo.ecommerce_review_vo import (
    EcommerceReviewDeclarationLine,
    EcommerceReviewDetail,
    EcommerceReviewPage,
    EcommerceReviewPurchaseGroup,
    EcommerceReviewPurchaseLine,
    EcommerceReviewSummary,
)


def _decimal_text(value):
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    if not number.is_finite():
        return None
    digits = format(number, "f")
    return digits.rstrip("0").rstrip(".") if "." in digits else digits


def _purchase_fields(row):
    return dict(
        id=str(row["id"]),
        orderNo=row["order_no"],
        supplier=row["supplier_name"] or "",
        packingLineId=row["source_line_key"] or "",
        itemCode=row["item_code"] or "",
        name=(row["declaration_name"] or row["item_name"] or "").strip(),
        model=row["specification"] or "",
        quantity=_decimal_text(row["quantity"]),
        unit=(row["unit"] or "").strip(),
        unitPrice=_decimal_text(row["unit_price"]),
        amount=_decimal_text(row["amount"]),
        currency=row["currency"] or "",
    )


def _compare(snapshot, purchases, *, current_approval, contracts):
    rows = snapshot.get("rows") or []
    # 同一箱单行只允许落到一个报关项，并且项号必须与生成时记录一致。
    by_packing = defaultdict(set)
    for index, row in enumerate(rows):
        for source in row.get("sources") or []:
            if packing := source.get("packingLineId"):
                by_packing[str(packing)].add(index)
    linked = defaultdict(list)
    unlinked = []
    unresolved_orders = set()
    for row in purchases:
        matches = by_packing.get(row["source_line_key"], ())
        if current_approval and len(matches) == 1:
            index = next(iter(matches))
            if str(rows[index].get("sequence") or "") == str(row["line_no"] or ""):
                linked[index].append(row)
                continue
        unresolved_orders.add(row["purchase_order_id"])
        unlinked.append(EcommerceReviewPurchaseLine(**_purchase_fields(row)))
    # 箱单关联有歧义的订单不能把整份合同挂到剩余报关项上。
    contracts = {key: value for key, value in contracts.items() if key not in unresolved_orders}
    originals = {
        str(row["id"]): EcommerceReviewPurchaseLine(**_purchase_fields(row))
        for row in purchases
        if row["purchase_order_id"] in contracts
    }
    by_item = contract_groups(linked, contracts)

    def display_rows(index):
        for ref, item, primary in by_item[index]:
            yield contract_group(ref, item, primary, originals)
        pending = [row for row in linked[index] if row["purchase_order_id"] not in contracts]
        for group, members in group_ecommerce_purchases(pending):
            yield EcommerceReviewPurchaseGroup(
                **_purchase_fields(group),
                members=[EcommerceReviewPurchaseLine(**_purchase_fields(row)) for row in members],
            )

    notice = None
    if unlinked:
        notice = (
            "已有子采购行无法对应当前报关项，请核实箱单行和报关项号。"
            if current_approval
            else "当前报关版本缺少有效海关审核，已有子采购行单独列出，待核实后再对照。"
        )
    return EcommerceReviewDetail(
        lines=[
            EcommerceReviewDeclarationLine(
                id=str(index + 1),
                lineNo=str(row.get("sequence") or index + 1),
                itemCode=row.get("hsCode") or "",
                name=row.get("declarationName") or "",
                model=row.get("model") or "",
                quantity=_decimal_text(row.get("quantity")),
                unit=row.get("declarationUnit") or "",
                unitPrice=_decimal_text(row.get("unitPrice")),
                amount=_decimal_text(row.get("totalAmount")),
                currency=row.get("currency") or "",
                purchases=list(display_rows(index)),
            )
            for index, row in enumerate(rows)
        ],
        unlinked=unlinked,
        notice=notice,
    )


class EcommerceReviewService:
    def __init__(self, engine, logistics_scope, contract_reader):
        self.engine = engine
        self.logistics_scope = logistics_scope
        self.contract_reader = contract_reader

    def _require_engine(self):
        if self.engine is None:
            raise ApiError(503, "业务数据库未配置")

    def listing(self, query):
        self._require_engine()
        if query.startDate and query.endDate and query.startDate > query.endDate:
            raise ApiError(400, "实际装柜开始日期不能晚于结束日期")
        try:
            with self.engine.connect() as connection:
                rows, counts, page, pages = ecommerce_review_listing(
                    connection,
                    self.logistics_scope,
                    document=search_terms(query.documentNo),
                    title=search_terms(query.declarantName),
                    supplier=search_terms(query.supplierName),
                    order_no=search_terms(query.purchaseOrderNo),
                    start=query.startDate.isoformat() if query.startDate else None,
                    end=query.endDate.isoformat() if query.endDate else None,
                    status=query.status,
                    page=query.page,
                    size=query.pageSize,
                )
        except SQLAlchemyError:
            raise ApiError(503, "电商报关单查询失败，请稍后重试") from None
        return EcommerceReviewPage(
            items=[
                EcommerceReviewSummary(
                    id=str(row["id"]),
                    containerNo=row["container_no"],
                    declarationNo=row["declaration_no"],
                    title=row["customs_title"],
                    sourceVersion=row["content_sha256"],
                    loadingDate=row["loading_date"],
                    orderCount=row["order_count"],
                    purchaseLineCount=row["line_count"],
                )
                for row in rows
            ],
            counts=counts,
            page=page,
            pages=pages,
            total=counts[query.status],
            pageSize=query.pageSize,
        )

    def detail(self, declaration_id):
        self._require_engine()
        try:
            with self.engine.connect() as connection:
                head, purchases = ecommerce_review_detail(connection, self.logistics_scope, declaration_id)
                if head is None:
                    raise ApiError(404, "当前物流环境中没有这张有效的电商报关单")
                number = head["declaration_no"]
                receipt = customs_receipt_dao.heads_by_numbers(connection, [number]).get(number)
                approval = receipt and customs_approval_dao.current(
                    connection, receipt, declaration_id, head["content_sha256"]
                )
                contracts = {}
                if approval and purchases:
                    expected = defaultdict(set)
                    for row in purchases:
                        expected[row["purchase_order_id"]].add(row["id"])
                    contracts = self.contract_reader(
                        connection, approval["id"], declaration_id, self.logistics_scope, expected
                    )
                return _compare(
                    head["snapshot"], purchases, current_approval=bool(approval), contracts=contracts
                )
        except SQLAlchemyError:
            raise ApiError(503, "电商报关明细读取失败，请稍后重试") from None
