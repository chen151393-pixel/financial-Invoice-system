"""应用装配：创建依赖、注册接口、管理生命周期。"""

import asyncio
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI

from .core.config import DEFAULT_WRITEBACK_TAIL_LIMIT, load_settings
from .core.database import make_business_engine
from .core.dependencies import Owner
from .core.events import EventBus
from .core.frontend import create_router as frontend_router
from .core.health import HealthCheck
from .core.health import create_router as health_router
from .core.middleware import RequestGuard, register_error_handlers
from .core.query_metrics import install_query_metrics
from .integrations.contract_archive import ContractArchive
from .integrations.feishu import FeishuClient
from .integrations.lemon.existing_account import LemonExistingAccount
from .integrations.lemon.invoice_client import LemonInvoiceClient
from .integrations.logistics.client import LogisticsClient
from .integrations.model_extraction import create_extractor
from .integrations.netsuite.client import NetSuite
from .integrations.netsuite.subpo_contract import connection_settings
from .integrations.wecom import WeComGroups
from .integrations.wecom_messaging import WeComMessaging
from .manage import verify_database
from .modules.identity.controller.access_controller import create_router as identity_access_router
from .modules.identity.controller.feishu_controller import create_router as feishu_login_router
from .modules.identity.controller.local_account_controller import create_router as local_account_router
from .modules.identity.controller.role_page_controller import create_router as role_page_router
from .modules.identity.controller.session_controller import create_router as identity_router
from .modules.identity.controller.user_business_controller import create_router as user_business_router
from .modules.identity.service.access_reader import AccessReader
from .modules.identity.service.access_service import AccessService
from .modules.identity.service.directory_preview_service import DirectoryPreviewService
from .modules.identity.service.directory_sync_service import DirectorySyncService
from .modules.identity.service.directory_sync_worker import DirectorySyncWorker
from .modules.identity.service.feishu_login_service import FeishuLoginService
from .modules.identity.service.role_page_service import RolePageService
from .modules.identity.service.session_service import IdentityService
from .modules.identity.service.user_access_preview import UserAccessPreviewService
from .modules.identity.service.user_business_service import UserBusinessService
from .modules.invoice.controller.invoice_controller import create_router as invoice_router
from .modules.invoice.public import InvoiceChanged, InvoiceChanging, InvoicesImported, LemonInvoicesStored
from .modules.invoice.service.import_service import ImportService
from .modules.invoice.service.invoice_service import InvoiceService
from .modules.invoice.service.invoice_stats_service import InvoiceStatsService
from .modules.invoice.service.lemon_invoice_service import on_lemon_invoices_fetched
from .modules.matching.controller.invoice_archive_controller import (
    create_router as invoice_archive_router,
)
from .modules.matching.controller.invoice_file_controller import JSON_BODY_LIMITS as INVOICE_FILE_BODY_LIMITS
from .modules.matching.controller.invoice_file_controller import create_router as invoice_file_router
from .modules.matching.controller.matching_controller import create_router as matching_router
from .modules.matching.controller.workbench_controller import create_router as workbench_router
from .modules.matching.public import (
    AllocationChanged,
    InvoiceMatchingChanged,
    LinesClosedByDifference,
    invoice_file_scope,
)
from .modules.matching.service import ledger_service
from .modules.matching.service.allocation_service import AllocationService
from .modules.matching.service.invoice_archive_service import InvoiceArchiveService
from .modules.matching.service.invoice_archive_worker import InvoiceArchiveWorker, queue_invoice_archives
from .modules.matching.service.invoice_file_service import InvoiceFileService
from .modules.matching.service.invoice_list_service import InvoiceListService
from .modules.matching.service.matching_query_service import MatchingQueryService
from .modules.matching.service.proposal_service import ProposalService, on_invoices_imported
from .modules.matching.service.task_proposal_service import on_basis_restored as on_task_basis_restored
from .modules.matching.service.task_proposal_service import on_review_approved as on_task_review_approved
from .modules.matching.service.workbench_service import WorkbenchService
from .modules.review.controller.customs_receipt_controller import create_router as customs_receipt_router
from .modules.review.controller.ecommerce_review_controller import create_router as ecommerce_review_router
from .modules.review.controller.review_controller import create_router as review_router
from .modules.review.policy.customs_import_policy import JSON_BODY_LIMITS as CUSTOMS_IMPORT_BODY_LIMITS
from .modules.review.public import (
    EcommerceApproved,
    EcommerceBasesReady,
    InvoiceReady,
    PurchaseBasisInvalidated,
    PurchaseBasisRestored,
    ReviewApproved,
)
from .modules.review.service.calculation_service import CalculationService, request_calculation
from .modules.review.service.calculation_worker import CalculationWorker
from .modules.review.service.customs_approval_service import CustomsApprovalService
from .modules.review.service.customs_import_service import CustomsImportService
from .modules.review.service.customs_import_worker import CustomsImportWorker
from .modules.review.service.customs_origin_refresh_service import on_logistics_origins_changed
from .modules.review.service.customs_receipt_service import CustomsReceiptService
from .modules.review.service.ecommerce_basis_service import on_ecommerce_orders_ready
from .modules.review.service.ecommerce_review_service import EcommerceReviewService
from .modules.review.service.purchase_basis_service import on_source_changed
from .modules.review.service.review_service import ReviewService
from .modules.review.service.task_release_service import on_finance_approved
from .modules.settlement.controller import bank_receipt_controller as settlement_bank_receipts
from .modules.settlement.controller import document_controller as settlement_documents
from .modules.settlement.controller import hk_receipt_controller as settlement_hk_receipt
from .modules.settlement.controller import ledger_controller as settlement_ledger
from .modules.settlement.controller import overview_controller as settlement_overview
from .modules.settlement.controller import party_controller as settlement_parties
from .modules.settlement.controller import receivable_controller as settlement_receivables
from .modules.settlement.controller.batch_controller import create_router as settlement_router
from .modules.settlement.controller.document_group_controller import (
    create_router as settlement_document_groups_router,
)
from .modules.settlement.controller.hk_workbench_controller import (
    create_router as settlement_hk_workbench_router,
)
from .modules.settlement.service.bank_receipt_service import (
    BankReceiptService as SettlementBankReceiptService,
)
from .modules.settlement.service.batch_service import BatchService as SettlementBatchService
from .modules.settlement.service.bill_model_reader import BillModelReader as SettlementBillModelReader
from .modules.settlement.service.bill_ocr import BillOcr as SettlementBillOcr
from .modules.settlement.service.bill_service import BillService as SettlementBillService
from .modules.settlement.service.candidate_service import CandidateService as SettlementCandidateService
from .modules.settlement.service.consignee_service import (
    initialize as initialize_settlement_consignees,
)
from .modules.settlement.service.consignee_service import (
    on_customs_receipts_saved,
)
from .modules.settlement.service.contract_service import ContractService as SettlementContractService
from .modules.settlement.service.declaration_detail_service import (
    DeclarationDetailService as SettlementDeclarationDetail,
)
from .modules.settlement.service.declaration_files import DeclarationFiles as SettlementDeclarationFiles
from .modules.settlement.service.direct_document_service import (
    DirectDocumentService as SettlementDirectDocuments,
)
from .modules.settlement.service.direct_document_source import DirectDocumentSource as SettlementDirectSource
from .modules.settlement.service.document_group_service import (
    DocumentGroupService as SettlementDocumentGroups,
)
from .modules.settlement.service.document_group_source import DocumentGroupSource as SettlementGroupSource
from .modules.settlement.service.document_merge_service import DocumentMergeService as SettlementDocumentMerge
from .modules.settlement.service.document_reader import DocumentReader as SettlementDocumentReader
from .modules.settlement.service.document_service import DocumentService as SettlementDocumentService
from .modules.settlement.service.document_store import DocumentStore as SettlementDocumentStore
from .modules.settlement.service.hk_receipt_service import HkReceiptService as SettlementHkReceiptService
from .modules.settlement.service.hk_workbench_service import (
    HkWorkbenchService as SettlementHkWorkbenchService,
)
from .modules.settlement.service.ledger_service import LedgerService as SettlementLedgerService
from .modules.settlement.service.overview_service import OverviewService as SettlementOverviewService
from .modules.settlement.service.package_service import PackageService as SettlementPackageService
from .modules.settlement.service.party_service import PartyService as SettlementPartyService
from .modules.settlement.service.receivable_service import ReceivableService as SettlementReceivableService
from .modules.source.controller import contract_stamp_controller
from .modules.source.controller.logistics_declaration_controller import (
    create_router as logistics_source_router,
)
from .modules.source.controller.relation_rebuild_controller import create_router as source_relation_router
from .modules.source.controller.supplier_controller import create_router as source_supplier_router
from .modules.source.controller.vendor_bill_controller import create_router as vendor_bill_router
from .modules.source.public import DeclarationService, EcommerceInvoicingReady, SourceChanged, SourceDirectory
from .modules.source.public import SubpoContractSource as SourceContracts
from .modules.source.service.contract_stamp_service import ContractStampService
from .modules.source.service.ecommerce_order_service import on_ecommerce_approved
from .modules.source.service.logistics_declaration_service import (
    LogisticsDeclarationService,
    on_logistics_declarations_fetched,
    on_logistics_snapshot_completed,
)
from .modules.source.service.relation_rebuild_service import RelationRebuildService
from .modules.source.service.relation_rebuild_worker import RelationRebuildWorker
from .modules.source.service.storage_service import StorageService as SourceStorageService
from .modules.source.service.supplier_service import SupplierService
from .modules.source.service.vendor_bill_query_service import VendorBillQueryService
from .modules.sync.controller import create_router as sync_router
from .modules.sync.controller.lemon_batch_controller import create_router as lemon_batch_router
from .modules.sync.controller.lemon_binding_controller import create_router as lemon_binding_router
from .modules.sync.controller.lemon_invoice_controller import create_router as lemon_invoice_router
from .modules.sync.controller.logistics_controller import create_router as logistics_router
from .modules.sync.controller.ns_plan_controller import create_router as ns_plan_router
from .modules.sync.controller.ns_run_controller import create_router as ns_run_router
from .modules.sync.controller.sync_health_controller import create_router as sync_health_router
from .modules.sync.controller.sync_history_controller import create_router as sync_history_router
from .modules.sync.public import (
    LemonInvoicesFetched,
    LogisticsDeclarationsFetched,
    LogisticsSnapshotCompleted,
)
from .modules.sync.pull_service import PullService
from .modules.sync.service import ConnectionService
from .modules.sync.service.lemon_account_service import LemonAccountService
from .modules.sync.service.lemon_attachment_service import LemonAttachmentService
from .modules.sync.service.lemon_batch_service import LemonBatchService
from .modules.sync.service.lemon_binding_service import LemonBindingService
from .modules.sync.service.lemon_invoice_service import LemonInvoiceService, on_lemon_invoices_stored
from .modules.sync.service.lemon_job_service import LemonJobService
from .modules.sync.service.lemon_plan_service import LemonPlanService
from .modules.sync.service.lemon_worker import LemonWorker
from .modules.sync.service.logistics_job_service import LogisticsJobService
from .modules.sync.service.logistics_plan_service import LogisticsPlanService
from .modules.sync.service.logistics_worker import LogisticsWorker
from .modules.sync.service.ns_batch_service import NsBatchService
from .modules.sync.service.ns_job_service import NsJobService
from .modules.sync.service.ns_plan_service import NsPlanService
from .modules.sync.service.ns_plan_worker import NsPlanWorker
from .modules.sync.service.ns_run_service import NsRunService
from .modules.sync.service.sync_health_service import SyncHealthService
from .modules.sync.service.sync_history_service import SyncHistoryService
from .modules.task.controller.board_controller import create_router as task_board_router
from .modules.task.controller.delivery_controller import create_router as delivery_router
from .modules.task.controller.ecommerce_contract_controller import create_router as ecommerce_contract_router
from .modules.task.controller.invoice_file_controller import create_router as task_invoice_file_router
from .modules.task.controller.recovery_controller import create_router as task_recovery_router
from .modules.task.controller.signed_contract_controller import create_router as signed_contract_router
from .modules.task.controller.signed_upload_controller import JSON_BODY_LIMITS
from .modules.task.controller.signed_upload_controller import create_router as signed_upload_router
from .modules.task.controller.supplier_configuration_controller import (
    create_router as supplier_configuration_router,
)
from .modules.task.controller.supplier_group_controller import create_router as task_group_router
from .modules.task.controller.supplier_owner_controller import create_router as supplier_owner_router
from .modules.task.controller.supplier_task_controller import create_router as supplier_task_router
from .modules.task.controller.task_controller import create_router as task_router
from .modules.task.public import review_task_outcomes
from .modules.task.service.closure_service import ClosureService, on_lines_closed_by_difference
from .modules.task.service.contract_context_reader import ContractContextReader
from .modules.task.service.contract_worker import ContractWorker
from .modules.task.service.declaration_document_service import DeclarationDocumentService
from .modules.task.service.delivery_receipt_service import DeliveryReceiptService
from .modules.task.service.delivery_reconcile_service import DeliveryReconcileService
from .modules.task.service.delivery_submit_service import DeliverySubmitService
from .modules.task.service.document_service import DocumentService
from .modules.task.service.ecommerce_contract_service import EcommerceContractService
from .modules.task.service.invoice_file_view_service import InvoiceFileViewService
from .modules.task.service.notification_service import NotificationService
from .modules.task.service.progress_service import on_allocation_changed
from .modules.task.service.recovery_service import RecoveryService
from .modules.task.service.signed_contract_revoke_service import SignedContractRevokeService
from .modules.task.service.signed_contract_service import SignedContractService
from .modules.task.service.signed_upload_service import SignedUploadService
from .modules.task.service.signed_upload_store import SignedUploadStore
from .modules.task.service.signed_upload_worker import SignedUploadWorker
from .modules.task.service.supplier_configuration_service import SupplierConfigurationService
from .modules.task.service.supplier_group_service import SupplierGroupService as TaskGroupService
from .modules.task.service.supplier_notification_service import SupplierNotificationService
from .modules.task.service.supplier_owner_service import SupplierOwnerService
from .modules.task.service.supplier_profile_service import SupplierProfileService
from .modules.task.service.supplier_task_service import SupplierTaskService
from .modules.task.service.task_board_service import TaskBoardService
from .modules.task.service.task_generation_service import on_ecommerce_invoicing_ready, on_review_approved
from .modules.task.service.task_service import TaskService
from .modules.task.service.wecom_directory_service import WecomDirectoryService
from .modules.task.service.wecom_directory_worker import WecomDirectoryWorker
from .modules.writeback.controller.task_controller import create_router as writeback_router
from .modules.writeback.policy.write_gate import WriteGate
from .modules.writeback.service.execute_service import ExecuteService as WritebackExecutor
from .modules.writeback.service.prepare_worker import PrepareWorker
from .modules.writeback.service.query_service import QueryService as WritebackQueries
from .modules.writeback.service.queue_service import on_matching_changed
from .modules.writeback.service.repair_service import RepairService as WritebackRepairs
from .modules.writeback.service.task_service import TaskService as WritebackTasks


def create_app(settings=None, ns=None, engine=None, wecom=None, lemon=None, lemon_invoices=None, feishu=None):
    settings = settings or load_settings()
    owns_engine = engine is None
    if engine is None:
        if not settings.business_database_url:
            raise ValueError("请配置 BUSINESS_DATABASE_URL 或 BUSINESS_MYSQL_*，正式运行统一使用业务MySQL")
        engine = make_business_engine(settings.business_database_url)
    install_query_metrics(engine)
    owns_lemon = lemon is None
    lemon = lemon or LemonExistingAccount(settings)
    owns_lemon_invoices = lemon_invoices is None
    lemon_invoices = lemon_invoices or LemonInvoiceClient(settings, lemon)
    owns_ns, owns_wecom, owns_feishu = ns is None, wecom is None, feishu is None
    feishu = feishu or FeishuClient(settings)
    wecom = wecom or WeComGroups(settings)
    ns = ns or NetSuite(settings)
    contract_ns = NetSuite(connection_settings(settings)) if settings.subpo_connection_file else ns
    health = HealthCheck(engine)

    @asynccontextmanager
    async def lifespan(_app):
        try:
            verify_database(engine)
            await asyncio.to_thread(initialize_settlement_consignees, engine)
            app.state.contract_worker.start()
            app.state.wecom_directory_worker.start()
            app.state.signed_upload_worker.start()
            app.state.lemon_worker.start()
            if settings.invoice_auto_archive_enabled:
                app.state.invoice_archive_worker.start()
            app.state.ns_plan_worker.start()
            app.state.logistics_worker.start()
            app.state.review_calculation_worker.start()
            app.state.customs_import_worker.start()
            app.state.source_relation_worker.start()
            app.state.directory_sync_worker.start()
            app.state.writeback_prepare_worker.start()
            health.start()
            yield
        finally:
            health.stop()
            if hasattr(app.state, "customs_import_worker"):
                await asyncio.to_thread(app.state.customs_import_worker.stop)
            if hasattr(app.state, "source_relation_worker"):
                await asyncio.to_thread(app.state.source_relation_worker.stop)
            if hasattr(app.state, "wecom_directory_worker"):
                await asyncio.to_thread(app.state.wecom_directory_worker.stop)
            if hasattr(app.state, "writeback_prepare_worker"):
                await asyncio.to_thread(app.state.writeback_prepare_worker.stop)
            if hasattr(app.state, "directory_sync_worker"):
                await asyncio.to_thread(app.state.directory_sync_worker.stop)
            if hasattr(app.state, "review_calculation_worker"):
                await asyncio.to_thread(app.state.review_calculation_worker.stop)
            if hasattr(app.state, "signed_upload_worker"):
                await asyncio.to_thread(app.state.signed_upload_worker.stop)
            if hasattr(app.state, "invoice_archive_worker"):
                await asyncio.to_thread(app.state.invoice_archive_worker.stop)
            if hasattr(app.state, "lemon_worker"):
                await asyncio.to_thread(app.state.lemon_worker.stop)
            if hasattr(app.state, "ns_plan_worker"):
                await asyncio.to_thread(app.state.ns_plan_worker.stop)
            if hasattr(app.state, "logistics_worker"):
                await asyncio.to_thread(app.state.logistics_worker.stop)
            if hasattr(app.state, "contract_worker"):
                await asyncio.to_thread(app.state.contract_worker.stop)
            if hasattr(app.state, "ns_runs"):
                await asyncio.to_thread(app.state.ns_runs.stop)
            if owns_lemon_invoices:
                lemon_invoices.close()
            if owns_lemon:
                lemon.close()
            if owns_wecom:
                await asyncio.to_thread(wecom.close)
            if owns_feishu:
                feishu.close()
            if owns_ns:
                ns.close()
            if contract_ns is not ns:
                contract_ns.close()
            if owns_engine:
                engine.dispose()

    app = FastAPI(title="NS 发票对账后端", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    identity = IdentityService(settings, AccessReader(engine))
    app.state.identity = identity
    app.include_router(
        role_page_router(RolePageService(engine, identity), UserAccessPreviewService(engine, identity))
    )
    app.add_middleware(
        RequestGuard,
        secure=settings.origin.startswith("https://"),
        json_body_limits={
            **CUSTOMS_IMPORT_BODY_LIMITS,
            **INVOICE_FILE_BODY_LIMITS,
            **JSON_BODY_LIMITS,
            **settlement_documents.JSON_BODY_LIMITS,
            **settlement_hk_receipt.JSON_BODY_LIMITS,
            **settlement_parties.JSON_BODY_LIMITS,
            **contract_stamp_controller.JSON_BODY_LIMITS,
            **settlement_bank_receipts.JSON_BODY_LIMITS,
        },
    )
    register_error_handlers(app)
    app.include_router(identity_router(identity, settings, feishu))
    app.include_router(local_account_router(identity.local_accounts))
    app.include_router(user_business_router(UserBusinessService(engine, identity)))
    app.include_router(
        feishu_login_router(FeishuLoginService(engine, feishu, identity, identity.access, settings), settings)
    )
    directory_sync = DirectorySyncService(engine, feishu)
    app.state.directory_sync_worker = DirectorySyncWorker(directory_sync)
    app.include_router(
        identity_access_router(
            AccessService(engine, identity, feishu),
            directory_sync,
            identity,
            DirectoryPreviewService(engine, identity, feishu),
        )
    )
    app.state.lemon_binding = LemonBindingService(
        settings, engine, lemon, require_admin=identity.require_admin
    )
    app.include_router(lemon_binding_router(app.state.lemon_binding))
    _register_business(app, settings, ns, contract_ns, wecom, engine, lemon_invoices)

    app.include_router(health_router(health))

    @app.get("/api/openapi.json", include_in_schema=False)
    def openapi(owner: Owner):
        return app.openapi()

    app.include_router(frontend_router(settings))
    return app


def create_events(*, writeback_queue_enabled=True, writeback_tail_limit=DEFAULT_WRITEBACK_TAIL_LIMIT):
    """关联写的订阅次序：任务生成/换版先于匹配重算，订阅方复用同一事务。"""
    events = EventBus()
    events.subscribe(LogisticsDeclarationsFetched, on_logistics_declarations_fetched)
    events.subscribe(LogisticsSnapshotCompleted, on_logistics_snapshot_completed)
    events.subscribe(LogisticsSnapshotCompleted, partial(on_logistics_origins_changed, events=events))
    from .modules.review.public import CustomsReceiptsSaved

    events.subscribe(CustomsReceiptsSaved, on_customs_receipts_saved)
    events.subscribe(
        InvoiceMatchingChanged,
        partial(on_matching_changed, tail_limit=writeback_tail_limit, enabled=writeback_queue_enabled),
    )
    events.subscribe(InvoiceMatchingChanged, queue_invoice_archives)
    events.subscribe(SourceChanged, partial(on_source_changed, events=events))
    events.subscribe(PurchaseBasisInvalidated, partial(ledger_service.on_basis_invalidated, events=events))
    events.subscribe(PurchaseBasisRestored, partial(ledger_service.on_basis_restored, events=events))
    events.subscribe(PurchaseBasisRestored, on_task_basis_restored)
    events.subscribe(InvoiceReady, on_review_approved)
    events.subscribe(ReviewApproved, partial(ledger_service.on_review_approved, events=events))
    events.subscribe(InvoiceReady, partial(ledger_service.on_review_approved, events=events))
    events.subscribe(InvoiceReady, on_task_review_approved)
    events.subscribe(ReviewApproved, partial(on_finance_approved, events=events))
    # 整张回执的采购和依据就绪后先生成全部任务，最后只重评一次已有发票。
    events.subscribe(EcommerceApproved, partial(on_ecommerce_approved, events=events))
    events.subscribe(EcommerceInvoicingReady, partial(on_ecommerce_orders_ready, events=events))
    events.subscribe(EcommerceBasesReady, on_ecommerce_invoicing_ready)
    events.subscribe(EcommerceBasesReady, partial(ledger_service.on_ecommerce_ready, events=events))
    events.subscribe(EcommerceBasesReady, on_task_review_approved)
    events.subscribe(SourceChanged, request_calculation)
    events.subscribe(ReviewApproved, request_calculation)
    events.subscribe(InvoiceChanging, ledger_service.on_invoice_changing)
    events.subscribe(InvoiceChanged, partial(ledger_service.on_invoice_changed, events=events))
    events.subscribe(InvoicesImported, on_invoices_imported)
    events.subscribe(LemonInvoicesFetched, partial(on_lemon_invoices_fetched, events=events))
    events.subscribe(LemonInvoicesStored, on_lemon_invoices_stored)
    events.subscribe(AllocationChanged, on_allocation_changed)
    events.subscribe(LinesClosedByDifference, on_lines_closed_by_difference)
    return events


def _register_business(app, settings, ns, contract_ns, wecom, engine, lemon_invoices):
    events = create_events(
        writeback_queue_enabled=settings.writeback_queue_enabled,
        writeback_tail_limit=settings.writeback_tail_limit_cny,
    )
    logistics_jobs = LogisticsJobService(
        engine, LogisticsClient(settings), events, app.state.identity.require_admin
    )
    logistics_plans = LogisticsPlanService(logistics_jobs)
    app.state.logistics_jobs = logistics_jobs
    app.state.logistics_worker = LogisticsWorker(logistics_plans, logistics_jobs)
    app.include_router(logistics_router(logistics_jobs, logistics_plans))
    app.include_router(
        logistics_source_router(
            LogisticsDeclarationService(engine, logistics_jobs.scope, app.state.identity.require_admin)
        )
    )
    lemon_accounts = LemonAccountService(app.state.lemon_binding, lemon_invoices)
    lemon_service = LemonInvoiceService(lemon_accounts, events)
    app.include_router(lemon_invoice_router(lemon_accounts, lemon_service))
    batches = LemonBatchService(lemon_accounts)
    plans = LemonPlanService(batches)
    app.include_router(lemon_batch_router(batches, plans))
    app.state.lemon_worker = LemonWorker(plans, LemonJobService(batches, lemon_service))
    app.include_router(vendor_bill_router(VendorBillQueryService(ns)))
    # source 保存来源，review 冻结依据，task 订阅审核通过生成任务。
    source_storage = SourceStorageService(ns, engine, events)
    relation_rebuild = RelationRebuildService(engine, events)
    app.state.source_relation_worker = RelationRebuildWorker(relation_rebuild)
    app.include_router(source_relation_router(relation_rebuild))
    declarations = DeclarationService(engine)
    review = ReviewService(
        engine,
        declarations,
        events,
        settings.review_unit_price_tolerance_cny,
        task_reader=review_task_outcomes,
    )
    from .modules.source.public import customs_origins_by_number, logistics_declarations_by_ids

    customs_origin_reader = partial(customs_origins_by_number, logistics_scope=logistics_jobs.scope)
    # 电商报关明细：按已识别来源主键读取物流快照，供回执比对使用。
    customs_logistics_reader = partial(logistics_declarations_by_ids, logistics_scope=logistics_jobs.scope)
    app.state.review_calculations = CalculationService(
        review,
        customs_origin_reader=customs_origin_reader,
        customs_logistics_reader=customs_logistics_reader,
    )
    app.state.review_calculation_worker = CalculationWorker(app.state.review_calculations)
    app.include_router(review_router(review))
    app.include_router(
        ecommerce_review_router(
            EcommerceReviewService(engine, logistics_jobs.scope, review_task_outcomes, events)
        )
    )
    customs_receipts = CustomsReceiptService(
        engine,
        task_reader=review_task_outcomes,
        events=events,
        title_reader=lemon_accounts.receipt_titles,
        origin_reader=customs_origin_reader,
        logistics_reader=customs_logistics_reader,
    )
    customs_imports = CustomsImportService(engine, customs_receipts, settings.customs_import_root)
    app.state.customs_import_worker = CustomsImportWorker(customs_imports)
    app.include_router(
        customs_receipt_router(
            customs_receipts,
            CustomsApprovalService(
                engine, events, origin_reader=customs_origin_reader, logistics_reader=customs_logistics_reader
            ),
            customs_imports,
        )
    )
    settlement_candidates = SettlementCandidateService(
        engine, hk_consignees=settings.settlement_hk_consignees, fee_alert=settings.settlement_fee_alert
    )
    settlement_reader = SettlementDocumentReader(
        lead_days=settings.settlement_contract_lead_days,
        declaration_files=SettlementDeclarationFiles(settings.subpo_archive_root),
    )
    settlement_store = SettlementDocumentStore(settings.settlement_document_root)
    # 提单识别：本地规则（文字层正则 + tesseract）始终启用；配置了识别模型时再补规则留空的字段
    settlement_bill_ocr = SettlementBillOcr(settings.settlement_ocr_command)
    bill_extractor = create_extractor(
        settings.settlement_bill_recognizer,
        base_url=settings.settlement_bill_model_base_url,
        api_key=settings.settlement_bill_model_api_key,
        model=settings.settlement_bill_model_name,
        timeout=settings.settlement_bill_model_timeout,
    )
    settlement_bill_model = SettlementBillModelReader(bill_extractor) if bill_extractor else None
    settlement_batch_views = SettlementBatchService(
        engine, settlement_candidates, settlement_reader, fee_alert=settings.settlement_fee_alert
    )
    app.include_router(settlement_router(settlement_candidates, settlement_batch_views))
    app.include_router(
        settlement_hk_receipt.create_router(
            SettlementHkReceiptService(
                engine,
                settlement_candidates,
                settlement_batch_views,
                settlement_store,
                fee_alert=settings.settlement_fee_alert,
            )
        )
    )
    app.include_router(
        settlement_hk_workbench_router(
            SettlementHkWorkbenchService(
                engine, settlement_candidates, settlement_reader, fee_alert=settings.settlement_fee_alert
            )
        )
    )
    settlement_views = SettlementDocumentService(engine, settlement_reader)
    app.include_router(
        settlement_documents.create_router(
            settlement_views,
            SettlementBillService(
                engine, settlement_store, settlement_views, settlement_bill_ocr, settlement_bill_model
            ),
            SettlementContractService(
                engine,
                settlement_store,
                settlement_reader,
                settlement_views,
                font_path=settings.settlement_pdf_font,
            ),
            SettlementPackageService(engine, settlement_store, settlement_reader),
        )
    )
    direct_views = SettlementDocumentService(
        engine, settlement_reader, SettlementDirectSource(settlement_candidates)
    )
    app.include_router(
        settlement_documents.create_router(
            direct_views,
            SettlementBillService(
                engine, settlement_store, direct_views, settlement_bill_ocr, settlement_bill_model
            ),
            SettlementContractService(
                engine,
                settlement_store,
                settlement_reader,
                direct_views,
                font_path=settings.settlement_pdf_font,
            ),
            SettlementPackageService(engine, settlement_store, settlement_reader, direct_views),
            direct_list=SettlementDirectDocuments(engine, settlement_candidates, settlement_reader),
        )
    )
    group_views = SettlementDocumentService(
        engine, settlement_reader, SettlementGroupSource(settlement_candidates)
    )
    settlement_groups = SettlementDocumentGroups(engine, settlement_candidates, settlement_reader)
    app.include_router(
        settlement_document_groups_router(settlement_groups, SettlementDocumentMerge(settlement_groups))
    )
    app.include_router(
        settlement_documents.create_router(
            group_views,
            SettlementBillService(
                engine, settlement_store, group_views, settlement_bill_ocr, settlement_bill_model
            ),
            SettlementContractService(
                engine,
                settlement_store,
                settlement_reader,
                group_views,
                font_path=settings.settlement_pdf_font,
            ),
            SettlementPackageService(engine, settlement_store, settlement_reader, group_views),
            groups=True,
        )
    )
    app.include_router(settlement_parties.create_router(SettlementPartyService(engine, settlement_store)))
    app.include_router(
        settlement_bank_receipts.create_router(SettlementBankReceiptService(engine, settlement_candidates))
    )
    app.include_router(
        settlement_ledger.create_router(SettlementLedgerService(engine, settlement_candidates))
    )
    settlement_receivable_views = SettlementReceivableService(
        engine, settlement_candidates, settlement_reader
    )
    app.include_router(
        settlement_overview.create_router(
            SettlementOverviewService(engine, settlement_candidates, settlement_receivable_views)
        )
    )
    app.include_router(
        settlement_receivables.create_router(
            settlement_receivable_views,
            SettlementDeclarationDetail(settlement_receivable_views, fee_alert=settings.settlement_fee_alert),
        )
    )
    directory = SourceDirectory(engine)
    archive = ContractArchive.from_settings(settings)
    contract_stamps = ContractStampService(engine, app.state.identity.require_admin)
    app.include_router(contract_stamp_controller.create_router(contract_stamps))
    contracts = SourceContracts(contract_ns, ContractContextReader(engine).read, contract_stamps.read)
    task_queries = TaskService(
        engine, directory, contracts, archive, settings, invoice_files_reader=invoice_file_scope
    )
    app.state.task_access = task_queries.require_line
    supplier_tasks = SupplierTaskService(task_queries)
    app.include_router(supplier_task_router(supplier_tasks, SupplierNotificationService(supplier_tasks)))
    app.include_router(supplier_owner_router(SupplierOwnerService(engine)))
    app.include_router(source_supplier_router(SupplierService(engine)))
    messaging = WeComMessaging(wecom)
    receipts = DeliveryReceiptService(engine, messaging)
    app.include_router(
        delivery_router(
            DeliverySubmitService(engine, settings, messaging, task_queries),
            receipts,
            DeliveryReconcileService(engine, messaging, receipts),
        )
    )
    documents = DocumentService(engine, directory, contracts, archive, task_queries)
    declaration_documents = DeclarationDocumentService(engine, directory, contracts, archive, task_queries)
    app.state.contract_worker = ContractWorker(engine, documents, declaration_documents)
    app.state.wecom_directory = WecomDirectoryService(engine, wecom)
    app.state.wecom_directory_worker = WecomDirectoryWorker(app.state.wecom_directory)
    supplier_groups = TaskGroupService(engine, directory, wecom, app.state.wecom_directory)
    app.include_router(task_group_router(supplier_groups, SupplierProfileService(engine, directory)))
    app.include_router(supplier_configuration_router(SupplierConfigurationService(engine, supplier_groups)))
    app.include_router(
        task_router(
            task_queries,
            documents,
            NotificationService(engine, task_queries),
            ClosureService(engine, task_queries),
            declaration_documents,
        )
    )
    app.include_router(task_board_router(TaskBoardService(engine, directory, task_queries)))
    app.include_router(ecommerce_contract_router(EcommerceContractService(engine)))
    app.include_router(task_invoice_file_router(InvoiceFileViewService(engine, archive, invoice_file_scope)))
    app.include_router(task_recovery_router(RecoveryService(engine, logistics_scope=logistics_jobs.scope)))
    signed_contracts = SignedContractService(engine, directory, archive, logistics_scope=logistics_jobs.scope)
    app.include_router(signed_contract_router(signed_contracts, SignedContractRevokeService(engine)))
    upload_store = SignedUploadStore(settings.signed_upload_root)
    app.state.signed_uploads = SignedUploadService(engine, upload_store)
    app.state.signed_upload_worker = SignedUploadWorker(
        engine, upload_store, signed_contracts, authorize=app.state.identity.require_upload_access
    )
    app.include_router(signed_upload_router(app.state.signed_uploads))
    # 发票导入 → matching 生成比对建议；比对通过 / 取消 → task 重算收票进度（均在发布方事务中）。
    app.include_router(
        invoice_router(ImportService(engine, events), InvoiceService(engine), InvoiceStatsService(engine))
    )
    matching_queries = MatchingQueryService(engine)
    writeback_tasks = WritebackTasks(
        engine,
        settings.account,
        queue_enabled=settings.writeback_queue_enabled,
        gate=WriteGate(settings),
        tail_limit=settings.writeback_tail_limit_cny,
    )
    writeback_queries = WritebackQueries(writeback_tasks, VendorBillQueryService(ns))
    writeback_executor = WritebackExecutor(writeback_tasks, ns)
    app.include_router(
        writeback_router(
            writeback_tasks, writeback_queries, writeback_executor, WritebackRepairs(writeback_tasks, ns)
        )
    )
    # 写入总开关只允许人工写入；另行开启自动回写后，后台才写入已就绪任务，白名单在每个任务上再判断。
    auto_write = (
        settings.writeback_auto_execute
        and settings.write_enabled
        and bool(settings.vendor_bill_writeback_script)
    )
    app.state.writeback_prepare_worker = PrepareWorker(
        writeback_tasks,
        writeback_queries,
        enabled=settings.writeback_query_enabled and bool(settings.vendor_bill_query_script),
        executor=writeback_executor if auto_write else None,
    )
    app.include_router(workbench_router(WorkbenchService(engine, logistics_scope=logistics_jobs.scope)))
    app.include_router(
        matching_router(
            matching_queries,
            AllocationService(engine, events, matching_queries),
            ProposalService(engine),
            InvoiceListService(engine),
        )
    )
    invoice_files = InvoiceFileService(engine, archive, logistics_scope=logistics_jobs.scope)
    app.state.invoice_archive_worker = InvoiceArchiveWorker(
        invoice_files, LemonAttachmentService(lemon_accounts)
    )
    app.include_router(invoice_file_router(invoice_files))
    app.include_router(
        invoice_archive_router(
            InvoiceArchiveService(
                engine, app.state.identity.require_admin, enabled=settings.invoice_auto_archive_enabled
            )
        )
    )
    pulls = PullService(settings, ns, source_storage)
    app.include_router(sync_router(ConnectionService(settings, ns), pulls))
    app.state.ns_runs = NsRunService(engine, pulls)
    app.include_router(ns_run_router(app.state.ns_runs))
    ns_batches = NsBatchService(engine, app.state.ns_runs, app.state.identity.require_admin)
    ns_plans = NsPlanService(ns_batches)
    app.include_router(ns_plan_router(ns_plans, ns_batches))
    app.include_router(sync_history_router(SyncHistoryService(engine, ns_batches, batches, logistics_jobs)))
    app.state.ns_plan_worker = NsPlanWorker(ns_plans, NsJobService(ns_batches, ns_plans))
    app.include_router(sync_health_router(SyncHealthService(engine, logistics_jobs.scope)))
