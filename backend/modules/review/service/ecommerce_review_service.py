"""核对电商报关行与已经生成的子采购行。"""

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy.exc import SQLAlchemyError

from backend.core import write_lock
from backend.core.errors import ApiError
from backend.core.search_terms import search_terms
from backend.modules.source.public import (
    ecommerce_contract_names,
    ecommerce_contract_rows,
    ecommerce_purchase_order_number,
    ecommerce_review_detail,
    ecommerce_review_listing,
    ecommerce_review_purchase_counts,
    logistics_parent_number_issues,
    purchase_lines,
)

from ..dao import customs_approval_dao, customs_receipt_dao, ecommerce_finance_dao, purchase_basis_dao
from ..mapper.ecommerce_contract_mapper import contract_group, contract_groups, purchase_order_numbers
from ..policy.ecommerce_invoicing_policy import (
    EXEMPT_REASON,
    ecommerce_invoicing_reason,
    parent_number_reason,
)
from ..policy.purchase_display_policy import format_skus, group_ecommerce_purchases
from ..vo.ecommerce_review_vo import (
    EcommerceFinanceReview,
    EcommerceReviewDeclarationLine,
    EcommerceReviewDetail,
    EcommerceReviewPage,
    EcommerceReviewPurchaseGroup,
    EcommerceReviewPurchaseLine,
    EcommerceReviewSummary,
)
from .basis_reader import current_logistics
from .customs_approval_service import publish_ecommerce
from .ecommerce_basis_service import finance_digest
from .ecommerce_review_status_reader import review_status_page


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


def _compare(snapshot, purchases, *, current_approval, contracts, finance):
    rows = snapshot.get("rows") or []
    sourced_rows = [(index, row) for index, row in enumerate(rows) if row.get("sources")]
    # 同一箱单行只允许落到一个报关项，并且项号必须与生成时记录一致。
    by_packing = defaultdict(set)
    snapshot_pos = defaultdict(set)
    for index, row in sourced_rows:
        for source in row["sources"]:
            if packing := source.get("packingLineId"):
                packing = str(packing)
                by_packing[packing].add(index)
                po = ecommerce_purchase_order_number(
                    {
                        "custom_order_no": source.get("customOrderNo"),
                        "purchase_order_no": source.get("purchaseOrderNo"),
                    }
                )
                snapshot_pos[(index, packing)].add(po)
    linked = defaultdict(list)
    snapshot_po_by_line = {}
    unlinked = []
    unresolved_orders = set()
    for row in purchases:
        matches = by_packing.get(row["source_line_key"], ())
        if current_approval and len(matches) == 1:
            index = next(iter(matches))
            # 老版按原 PO 拆单时未存项号，仅允许已唯一命中本报关单箱单行的旧订单缺省项号。
            legacy = not row["line_no"] and row["order_identity"].startswith("ecom:")
            if legacy or str(rows[index].get("sequence") or "") == str(row["line_no"] or ""):
                linked[index].append(row)
                numbers = snapshot_pos[(index, row["source_line_key"])]
                if len(numbers) == 1:
                    snapshot_po_by_line[str(row["id"])] = next(iter(numbers))
                continue
        unresolved_orders.add(row["purchase_order_id"])
        unlinked.append(EcommerceReviewPurchaseLine(**_purchase_fields(row)))
    # 仅为已核实报关项的采购行展示合同来源中的 PO。整份合同有歧义时，已核实行仍可展示各自的 PO。
    po_by_line = {
        source["id"]: source["purchaseOrderNo"]
        for contract in contracts.values()
        for item in contract["items"]
        for source in item["sources"]
        if source.get("purchaseOrderNo")
    }
    po_by_line = {**snapshot_po_by_line, **po_by_line}
    contracts = {key: value for key, value in contracts.items() if key not in unresolved_orders}
    originals = {
        str(row["id"]): EcommerceReviewPurchaseLine(
            **_purchase_fields(row),
            purchaseOrderNos=[po] if (po := po_by_line.get(str(row["id"]))) else [],
        )
        for rows in linked.values()
        for row in rows
    }
    by_item = contract_groups(linked, contracts, originals)

    def display_rows(index):
        for ref, item, primary in by_item[index]:
            yield contract_group(ref, item, primary, originals)
        pending = [row for row in linked[index] if row["purchase_order_id"] not in contracts]
        for group, members in group_ecommerce_purchases(pending, po_by_line):
            originals_for_group = [originals[str(row["id"])] for row in members]
            yield EcommerceReviewPurchaseGroup(
                **_purchase_fields(group),
                purchaseOrderNos=(
                    purchase_order_numbers(originals_for_group)
                    if members
                    else originals[str(group["id"])].purchaseOrderNos
                ),
                members=originals_for_group,
            )

    notice = None
    if unlinked:
        notice = (
            "已有子采购行无法对应当前报关项，请核实箱单行和报关项号。"
            if current_approval
            else "当前报关版本缺少有效海关审核，已有子采购行单独列出，待核实后再对照。"
        )
    if finance.allowed and (unlinked or not contracts or any(not linked[index] for index, _ in sourced_rows)):
        finance = EcommerceFinanceReview(allowed=False, reason="请先核实有采购来源的报关项与子采购的对应关系")
    return EcommerceReviewDetail(
        finance=finance,
        lines=[
            EcommerceReviewDeclarationLine(
                id=str(index + 1),
                lineNo=str(row.get("sequence") or index + 1),
                itemCode=row.get("hsCode") or "",
                sku=format_skus(line["item_code"] for line in linked[index]),
                name=row.get("declarationName") or "",
                model=row.get("model") or "",
                quantity=_decimal_text(row.get("quantity")),
                unit=row.get("declarationUnit") or "",
                unitPrice=_decimal_text(row.get("unitPrice")),
                amount=_decimal_text(row.get("totalAmount")),
                currency=row.get("currency") or "",
                purchases=list(display_rows(index)),
            )
            for index, row in sourced_rows
        ],
        unlinked=unlinked,
        notice=notice,
    )


class EcommerceReviewService:
    def __init__(self, engine, logistics_scope, task_reader, events):
        self.engine = engine
        self.logistics_scope = logistics_scope
        self.task_reader = task_reader
        self.events = events

    def _require_engine(self):
        if self.engine is None:
            raise ApiError(503, "业务数据库未配置")

    def listing(self, query):
        self._require_engine()
        if query.startDate and query.endDate and query.startDate > query.endDate:
            raise ApiError(400, "实际装柜开始日期不能晚于结束日期")
        try:
            with self.engine.connect() as connection:
                if connection.dialect.name == "mysql":
                    connection = connection.execution_options(isolation_level="REPEATABLE READ")
                rows = ecommerce_review_listing(
                    connection,
                    self.logistics_scope,
                    document=search_terms(query.documentNo),
                    container=search_terms(query.containerNo),
                    title=search_terms(query.declarantName),
                    supplier=search_terms(query.supplierName),
                    order_no=search_terms(query.purchaseOrderNo),
                    start=query.startDate.isoformat() if query.startDate else None,
                    end=query.endDate.isoformat() if query.endDate else None,
                )
                selected, counts, page, pages = review_status_page(
                    connection, self.logistics_scope, rows, self.task_reader, query
                )
                purchase_counts = ecommerce_review_purchase_counts(
                    connection, self.logistics_scope, [row["id"] for row, _, _ in selected]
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
                    orderCount=orders,
                    purchaseLineCount=lines,
                    approvalProgress=progress,
                    anomalyReason=anomaly,
                )
                for row, progress, anomaly in selected
                for orders, lines in (purchase_counts.get(row["id"], (0, 0)),)
            ],
            counts=counts,
            page=page,
            pages=pages,
            total=counts[query.status],
            pageSize=query.pageSize,
        )

    def _read(self, connection, declaration_id, *, lock=False):
        head, purchases = ecommerce_review_detail(connection, self.logistics_scope, declaration_id)
        if head is None:
            raise ApiError(404, "当前物流环境中没有这张有效的电商报关单")
        number = head["declaration_no"]
        invoice_block = ecommerce_invoicing_reason(head["customs_title"])
        receipt = customs_receipt_dao.heads_by_numbers(connection, [number], lock=lock).get(number)
        approval = receipt and customs_approval_dao.current(
            connection, receipt, declaration_id, head["content_sha256"]
        )
        if approval and not current_logistics(connection, [approval["id"]]):
            approval = None
        contracts = {}
        finance = EcommerceFinanceReview(allowed=False, reason="请先完成当前版本的海关审核")
        if approval and purchases:
            key = approval["id"]
            order_ids = sorted({row["purchase_order_id"] for row in purchases})
            names = ecommerce_contract_names(connection, order_ids)
            items = ecommerce_contract_rows(connection, order_ids)
            contracts = {
                order: {"filename": names[order], "items": items[order]}
                for order in order_ids
                if order in names and items.get(order)
            }
            saved = ecommerce_finance_dao.by_approvals(connection, [key]).get(key)
            outcome = self.task_reader(connection, [], customs_approval_ids=[key]).get(key, {})
            sources = purchase_lines(connection, [row["id"] for row in purchases], lock=lock)
            token = finance_digest(key, head, sources)
            has_tasks = bool(outcome.get("ids")) and not outcome.get("missing_basis")
            # 双审上线前仅凭海关审核生成的任务：由财务人员按当前版本补审，不自动补录通过记录。
            supplement = not saved and has_tasks and invoice_block != EXEMPT_REASON
            if saved:
                supplement = purchase_basis_dao.frozen_before(connection, key, saved["approved_at"])
                if saved["purchase_sha256"] != token:
                    reason = "财务审核后采购来源已变化，请核实"
                elif invoice_block:
                    reason = f"财务审核已通过，{invoice_block}"
                elif has_tasks and supplement:
                    reason = "历史单审已补做财务审核，沿用原开票任务和开票依据"
                elif has_tasks:
                    reason = "财务审核已通过，开票任务已生成"
                else:
                    reason = "财务审核已通过，开票任务待恢复"
                finance = EcommerceFinanceReview(
                    allowed=False,
                    reason=reason,
                    supplement=supplement,
                    approvedBy=saved["approved_by"],
                    approvedAt=saved["approved_at"].replace(tzinfo=UTC).isoformat(),
                    note=saved["note"] or "",
                )
            elif len(sources) != len(purchases) or len(contracts) != len(order_ids):
                finance = EcommerceFinanceReview(allowed=False, reason="子采购明细不完整，请先核实来源")
            elif reason := parent_number_reason(
                head["customs_title"], logistics_parent_number_issues(head["snapshot"] or {})
            ):
                finance = EcommerceFinanceReview(allowed=False, reason=reason)
            else:
                if supplement:
                    reason = "历史单审补做财务审核。通过后只新增财务审核记录，原开票任务和收票记录不变"
                elif invoice_block:
                    reason = f"审核整张报关单。{invoice_block}"
                else:
                    reason = "审核整张报关单，通过后生成开票任务"
                finance = EcommerceFinanceReview(
                    allowed=True, token=token, reason=reason, supplement=supplement
                )
        elif approval:
            finance = EcommerceFinanceReview(allowed=False, reason="尚未生成子采购，请先核实物流来源")
        detail = _compare(
            head["snapshot"], purchases, current_approval=bool(approval), contracts=contracts, finance=finance
        )
        return detail, receipt, approval, invoice_block

    def detail(self, declaration_id):
        self._require_engine()
        try:
            with self.engine.connect() as connection:
                return self._read(connection, declaration_id)[0]
        except SQLAlchemyError:
            raise ApiError(503, "电商报关明细读取失败，请稍后重试") from None

    def approve(self, declaration_id, body, owner):
        self._require_engine()
        if owner.startswith("service:"):
            raise ApiError(403, "服务身份不能进行财务审核")
        try:
            with write_lock.transaction(self.engine) as connection:
                detail, receipt, approval, invoice_block = self._read(connection, declaration_id, lock=True)
                if not detail.finance.allowed or not approval:
                    raise ApiError(409, detail.finance.reason)
                if detail.finance.token != body.token:
                    raise ApiError(409, "海关审核或采购版本已变化，请刷新后重新核对")
                key = approval["id"]
                ecommerce_finance_dao.approve(
                    connection,
                    key,
                    body.token,
                    owner,
                    body.note.strip(),
                    datetime.now(UTC).replace(tzinfo=None),
                )
                rows = customs_receipt_dao.current_lines(connection, [receipt["id"]])[receipt["id"]]
                publish_ecommerce(connection, self.events, receipt, rows, declaration_id, key, owner)
                if not invoice_block:
                    outcome = self.task_reader(connection, [], customs_approval_ids=[key]).get(key, {})
                    if not outcome.get("ids") or outcome.get("missing_basis"):
                        raise ApiError(409, "开票任务未完整生成，本次财务审核未保存")
                return self._read(connection, declaration_id)[0]
        except SQLAlchemyError:
            raise ApiError(503, "财务审核结果暂无法确认，请刷新核实后再操作") from None
