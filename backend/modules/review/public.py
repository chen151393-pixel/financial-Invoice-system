"""review 模块对外门面：其他模块唯一可以导入的文件。"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from .service.basis_reader import basis_versions as basis_versions
from .service.basis_reader import current_bases as current_bases
from .service.contract_reader import contract_customs_context as contract_customs_context
from .service.customs_export_reader import customs_export_dates as customs_export_dates
from .service.settlement_reader import settlement_consignee_names as settlement_consignee_names
from .service.settlement_reader import settlement_declaration_lines as settlement_declaration_lines
from .service.settlement_reader import settlement_declarations as settlement_declarations
from .service.workbench_reader import review_approval_times as review_approval_times
from .service.workbench_reader import workbench_reviews as workbench_reviews


@dataclass(frozen=True)
class ApprovedLine:
    """审核冻结的一条子采购行（开票口径），task 模块据此生成任务行。"""

    review_line_id: int
    purchase_order_id: int
    purchase_line_id: int
    supplier_id: int | None
    company_id: int | None
    order_no: str
    currency: str | None
    quantity: Decimal | None
    unit: str | None
    amount: Decimal | None
    purchase_basis_id: int | None = None


@dataclass(frozen=True)
class ReviewApproved:
    """财务审核通过（在审核事务中发布）。superseded_review_id 为被本次替代的上一条有效审核。"""

    review_id: int
    superseded_review_id: int | None
    ns_account: str
    customs_declaration_id: int
    record_no: str | None
    revision: int
    approved_by: str
    lines: tuple[ApprovedLine, ...]


__all__ = [
    "ApprovedLine",
    "ReviewApproved",
    "InvoiceReady",
    "PurchaseBasisInvalidated",
    "CustomsReceiptsSaved",
]


@dataclass(frozen=True)
class CustomsReceiptsSaved:
    """回执保存完成，在同一事务内通知订阅方登记客户名称；不代表审核通过。"""

    consignees: tuple[str, ...]
    saved_at: datetime


@dataclass(frozen=True)
class PurchaseBasisInvalidated:
    purchase_line_ids: tuple[int, ...]
    reason: str


@dataclass(frozen=True)
class InvoiceReady(ReviewApproved):
    """海关与财务两项当前版本均已审核，允许生成开票任务。"""
