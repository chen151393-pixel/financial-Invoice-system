"""source 对外只读门面与来源变化事件。"""

from dataclasses import dataclass
from decimal import Decimal

from backend.core.unit_labels import unit_label

from .dao.logistics_declaration_dao import basis_versions as logistics_basis_versions
from .dao.logistics_declaration_dao import run_counts as logistics_run_counts
from .dao.purchase_order_dao import lines as purchase_order_lines
from .dao.supplier_owner_directory_dao import directory as supplier_owner_directory
from .dao.unit_dictionary_dao import unit_names
from .mapper.contract_preview_mapper import preview_rows as ecommerce_contract_preview
from .policy.admission_policy import admission_issues, admission_reason
from .policy.declared_price_policy import (
    declared_cny,
    declared_unit_price,
    declared_unit_price_cny,
    pick_sales_order,
)
from .policy.ecommerce_contract_policy import purchase_order_number as ecommerce_purchase_order_number
from .policy.logistics_invoicing_policy import invoicing_issues as logistics_invoicing_issues
from .policy.logistics_invoicing_policy import parent_number_issues as logistics_parent_number_issues
from .service.contract_service import SubpoContractSource
from .service.customs_number_reader import declarant_names_by_number as declarant_names_by_number
from .service.customs_number_reader import declaration_refs_by_number as declaration_refs_by_number
from .service.customs_number_reader import declarations_by_number, declarations_from_refs
from .service.customs_origin_reader import (
    customs_origins_by_number,
    logistics_job_numbers,
)
from .service.declaration_service import DeclarationService, digest, snapshot, snapshots, snapshots_for_digest
from .service.directory_service import (
    SourceDirectory,
    china_day_range,
    declaration_archive_heads,
    declaration_ids_created,
)
from .service.ecommerce_contract_service import contract_rows as ecommerce_contract_rows
from .service.ecommerce_contract_service import contracts as ecommerce_contracts
from .service.ecommerce_contract_service import filenames as ecommerce_contract_names
from .service.logistics_declaration_reader import (
    declarations_by_ids as logistics_declarations_by_ids,
)
from .service.logistics_declaration_reader import (
    ecommerce_review_detail,
    ecommerce_review_listing,
    ecommerce_review_purchase_counts,
    ecommerce_review_purchase_line_ids,
    ecommerce_workbench_heads,
)
from .service.logistics_declaration_reader import invoicing_issues_by_ids as logistics_invoicing_issues_by_ids
from .service.logistics_declaration_reader import sources_by_ids as logistics_declaration_sources_by_ids
from .service.logistics_legacy_reader import logistics_legacy_state
from .service.purchase_context import line_declarations, purchase_lines, supplier_line_ids
from .service.workbench_reader import workbench_declarations, workbench_line_labels, workbench_purchases
from .service.writeback_context import parent_sub_order_counts, writeback_context

__all__ = [
    "logistics_legacy_state",
    "customs_origins_by_number",
    # 物流来源明细只读（review）：{来源主键: 比对用报关来源}，行口径为上游申报单位与总金额
    "logistics_declarations_by_ids",
    "logistics_basis_versions",
    "logistics_declaration_sources_by_ids",
    "logistics_invoicing_issues",
    "logistics_invoicing_issues_by_ids",
    # 电商财务审核前核对马帮自定义单号（NS 母采购单号），缺失时不放行开票
    "logistics_parent_number_issues",
    # 电商子采购合同：通知时实时生成字节，不写共享盘、不留归档记录
    "ecommerce_contracts",
    "ecommerce_contract_preview",
    "ecommerce_contract_rows",
    "ecommerce_contract_names",
    "ecommerce_purchase_order_number",
    "ecommerce_review_listing",
    "ecommerce_review_purchase_counts",
    "ecommerce_review_purchase_line_ids",
    "ecommerce_workbench_heads",
    "ecommerce_review_detail",
    "logistics_job_numbers",
    "logistics_run_counts",
    "supplier_owner_directory",
    "purchase_order_lines",
    "writeback_context",
    # 回写自动对应账单（writeback）：NS 母单内部 ID → 本地有效子采购单张数
    "parent_sub_order_counts",
    # 报关单准入（已出库）：有真实报关单号且有关联子采购单
    "admission_issues",
    "admission_reason",
    "workbench_declarations",
    "workbench_purchases",
    "workbench_line_labels",
    "unit_names",
    "unit_label",
    # 子采购合同只读取数
    "SubpoContractSource",
    # 报关单读取（review）：DeclarationService 提供分页/索引/完整内容/审核锁；
    # snapshot、digest 供调用方在 DeclarationService.locked() 的同一连接中读取并核对摘要
    "DeclarationService",
    "digest",
    "snapshot",
    "snapshots",
    "snapshots_for_digest",
    # 来源目录（task）：供应商、采购公司、子采购单号与行品名的只读查询
    "SourceDirectory",
    "declaration_archive_heads",
    # 子采购行比对上下文（matching）：purchase_lines(connection, line_ids) → {ID: 上下文含 digest}
    "purchase_lines",
    "supplier_line_ids",
    # 子采购行所属子采购单号与报关单 ID（matching 归档发票文件）
    "line_declarations",
    # 申报价换算为人民币（按对应销售单汇率）：review 申报幅度；
    # declared_unit_price 给出原币申报单价及是否试算（NS 未填时按报关金额 ÷ 报关数量）
    "declared_cny",
    "declared_unit_price",
    "declared_unit_price_cny",
    "pick_sales_order",
    # 中国日期区间换算为 UTC 区间（报关单创建日期筛选）
    "china_day_range",
    "declaration_ids_created",
    # 海关回执比对（review）：按真实报关单号读取有效报关单与报关口径行
    "declarations_by_number",
    "declarations_from_refs",
    "SourceChanged",
    "EcommerceInvoicingReady",
    "EcommerceOrder",
    "EcommerceOrderLine",
]


@dataclass(frozen=True)
class SourceChanged:
    ns_account: str
    purchase_line_ids: tuple[int, ...]
    reason: str = "采购来源关键内容变化，需重新审核"


@dataclass(frozen=True)
class EcommerceInvoicingReady:
    """整张报关单的子采购已就绪，在同一事务冻结依据并生成任务。"""

    declaration_no: str
    logistics_declaration_id: int
    approval_id: int
    source_scope: str
    approved_by: str
    orders: tuple["EcommerceOrder", ...]


@dataclass(frozen=True)
class EcommerceOrder:
    purchase_order_id: int
    order_no: str
    currency: str | None
    supplier_id: int | None
    company_id: int | None
    lines: tuple["EcommerceOrderLine", ...]


@dataclass(frozen=True)
class EcommerceOrderLine:
    """电商子采购行（开票口径），task 据此生成电商任务行。"""

    purchase_line_id: int
    quantity: "Decimal | None"
    unit: str | None
    amount: "Decimal | None"
