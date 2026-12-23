"""review 模块对外门面：其他模块唯一可以导入的文件。"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from .policy.ecommerce_invoicing_policy import EXEMPT_REASON as ECOMMERCE_INVOICE_EXEMPT_REASON
from .policy.ecommerce_invoicing_policy import INVOICING_TITLES as ECOMMERCE_INVOICING_TITLES
from .policy.ecommerce_invoicing_policy import ecommerce_invoicing_reason as ecommerce_invoicing_reason
from .policy.ecommerce_invoicing_policy import ecommerce_invoicing_title as ecommerce_invoicing_title
from .service.basis_reader import basis_versions as basis_versions
from .service.basis_reader import current_bases as current_bases
from .service.basis_reader import ecommerce_finance_ids as ecommerce_finance_ids
from .service.contract_reader import contract_customs_context as contract_customs_context
from .service.contract_reader import ecommerce_contract_contexts as ecommerce_contract_contexts
from .service.customs_export_reader import customs_export_dates as customs_export_dates
from .service.customs_export_reader import ecommerce_export_facts as ecommerce_export_facts
from .service.settlement_reader import settlement_consignee_names as settlement_consignee_names
from .service.settlement_reader import settlement_declaration_lines as settlement_declaration_lines
from .service.settlement_reader import settlement_declarations as settlement_declarations
from .service.workbench_reader import ecommerce_pending_reviews as ecommerce_pending_reviews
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
    "PurchaseBasisRestored",
    "CustomsReceiptsSaved",
    "EcommerceApproved",
    "EcommerceBasesReady",
    "EcommerceBasisLine",
    "EcommerceReceiptLine",
    "ECOMMERCE_INVOICE_EXEMPT_REASON",
    "ECOMMERCE_INVOICING_TITLES",
    "ecommerce_invoicing_reason",
    "ecommerce_invoicing_title",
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
class PurchaseBasisRestored:
    """来源恢复为冻结时的内容，原开票依据和任务继续有效，不产生新的审核版本。"""

    purchase_line_ids: tuple[int, ...]
    reason: str


@dataclass(frozen=True)
class InvoiceReady(ReviewApproved):
    """海关与财务两项当前版本均已审核，允许生成开票任务。"""


@dataclass(frozen=True)
class EcommerceReceiptLine:
    """电商海关审核冻结的一条海关回执明细，供 source 生成电商子采购行。"""

    item_no: str
    name: str
    specification: str | None
    deal_quantity: Decimal | None
    deal_unit: str
    currency: str | None


@dataclass(frozen=True)
class EcommerceApproved:
    """电商海关审核后生成子采购单，财务审核时复核原单。"""

    receipt_id: int
    declaration_no: str
    logistics_declaration_id: int
    approval_id: int
    approved_by: str
    lines: tuple[EcommerceReceiptLine, ...]


@dataclass(frozen=True)
class EcommerceBasesReady:
    """同一回执下的采购行已冻结；任务按子采购单生成，匹配按回执统一重评。"""

    approval_id: int
    logistics_declaration_id: int
    declaration_no: str
    source_scope: str
    approved_by: str
    lines: tuple["EcommerceBasisLine", ...]
    purchase_title: str


@dataclass(frozen=True)
class EcommerceBasisLine:
    purchase_line_id: int
    purchase_basis_id: int
    purchase_order_id: int
    supplier_id: int
    company_id: int | None
    currency: str
    quantity: Decimal
    unit: str
    amount: Decimal
