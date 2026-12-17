"""财务列表只读持久化快照；不读取来源明细、不计算申报幅度。"""

from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.modules.identity.public import actor_names
from backend.modules.source.public import declaration_ids_created

from ..dao import declaration_snapshot_dao
from ..policy.auto_review_policy import margin_flags
from ..policy.calculation_policy import FAILED_REASON, PENDING_REASON, calculation_key
from ..vo.review_vo import AutoReview, Declaration, DeclarationDetails, ReviewList, SupplierOption
from .approval_progress_reader import read_progress
from .customs_approved_reader import approved_declaration_ids


def month_bounds_utc(now):
    local = now.astimezone(timezone(timedelta(hours=8))).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    following = (local + timedelta(days=32)).replace(day=1)
    return tuple(bound.astimezone(UTC).replace(tzinfo=None) for bound in (local, following))


def _show_calculation(group, row):
    group.calculatedAt = row["calculated_at"].replace(tzinfo=UTC).isoformat()
    if row["fresh"]:
        return
    reason = FAILED_REASON if row["last_error"] else PENDING_REASON
    group.calculationStatus = "failed" if row["last_error"] else "pending"
    group.autoReview = AutoReview(eligible=False, reasons=[reason])
    group.review.allowed = False
    group.review.reason = reason
    group.marginAlert = group.unitMismatch = group.quantityMismatch = False
    for line in group.customsLines:
        line.margin, line.marginStatus, line.marginNote = "", "unavailable", reason
        line.grossMargin = ""
        line.declaredUnitPriceCny, line.originalUnitPriceCny = "", ""
        line.originalPrice = line.purchaseUnitPriceUsd = line.declaredUnitPriceUsd = ""
        line.purchasePriceNote = reason


class ReviewQueryService:
    def __init__(self, engine, tolerance, task_reader=None):
        self.engine, self.key = engine, calculation_key(tolerance)
        self.task_reader = task_reader

    def details(self, ids):
        try:
            with self.engine.connect() as connection:
                rows = declaration_snapshot_dao.detail_rows(
                    connection, sorted({int(value) for value in ids}), self.key
                )
        except SQLAlchemyError:
            raise ApiError(503, "报关明细读取失败，请稍后重试") from None
        details = []
        for row in rows:
            group = Declaration.model_validate_json(row["payload"])
            _show_calculation(group, row)
            details.append(
                DeclarationDetails(
                    id=group.id,
                    contentSha256=group.contentSha256,
                    calculatedAt=group.calculatedAt,
                    calculationStatus=group.calculationStatus,
                    customsLines=group.customsLines,
                    unlinkedLines=group.unlinkedLines,
                )
            )
        return details

    def browse(self, query):
        try:
            with self.engine.connect() as connection:
                # 同一快照内读取计数、页面和队列，避免后台发布恰好夹在两条查询之间。
                if connection.dialect.name == "mysql":
                    connection = connection.execution_options(isolation_level="REPEATABLE READ")
                with connection.begin():
                    declaration_ids = (
                        declaration_ids_created(connection, query.createdFrom, query.createdTo)
                        if query.createdFrom
                        else None
                    )
                    month_start, month_end = month_bounds_utc(datetime.now(UTC))
                    counts, total, page, suppliers, jobs = declaration_snapshot_dao.browse(
                        connection,
                        query,
                        self.key,
                        month_start,
                        month_end,
                        declaration_ids,
                        customs_approved_ids=approved_declaration_ids(connection),
                    )
                    groups = [Declaration.model_validate_json(row["payload"]) for row in page]
                    reviewer_names = actor_names(connection, (g.review.reviewedBy for g in groups))
                    progress = read_progress(
                        connection,
                        {g.id: (g.declaration, int(g.id)) for g in groups},
                        self.task_reader,
                        finance_views={int(g.id): g.review for g in groups},
                    )
        except SQLAlchemyError:
            raise ApiError(503, "财务计算结果读取失败，请检查数据库及迁移状态") from None
        for group, row in zip(groups, page, strict=True):
            actor = group.review.reviewedBy
            group.review.reviewedByName = reviewer_names.get(actor) if actor else None
            group.approvalProgress = progress[group.id]
            if query.includeDetails:
                flags = margin_flags({"status": line.marginStatus} for line in group.customsLines)
                group.marginAlert = flags["marginAlert"]
                group.unitMismatch = flags["unitMismatch"]
                group.quantityMismatch = flags["quantityMismatch"]
            else:
                group.marginAlert = bool(row["margin_alert"])
                group.unitMismatch = bool(row["unit_mismatch"])
                group.quantityMismatch = bool(row["quantity_mismatch"])
            _show_calculation(group, row)
        notices = [
            f"账套 {job['ns_account']}：{FAILED_REASON if job['last_error'] else PENDING_REASON}。"
            "当前显示上次完成的单据快照和状态统计；异常及可自动审核计数暂不包含该账套。"
            for job in jobs
            if (not query.account or job["ns_account"] == query.account)
            and (job["requested_revision"] != job["completed_revision"] or job["calculation_key"] != self.key)
        ]
        counts.update(
            customs=sum(g.customsCount for g in groups),
            purchase=sum(g.purchaseCount for g in groups),
            shown=len(groups),
        )
        return ReviewList(
            groups=groups,
            counts=counts,
            notices=notices,
            accounts=[job["ns_account"] for job in jobs],
            suppliers=[SupplierOption(id=str(row["supplier_id"]), name=row["name"]) for row in suppliers],
            page=query.page,
            pageSize=query.pageSize,
            total=total,
            pages=max(1, (total + query.pageSize - 1) // query.pageSize),
        )
