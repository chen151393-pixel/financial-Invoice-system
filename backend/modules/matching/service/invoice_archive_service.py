"""管理员查看未完成的自动归档任务并重新归档；只调整队列，下载与核对仍由后台任务执行。"""

import logging
from datetime import UTC, datetime

from backend.core.errors import ApiError
from backend.core.write_lock import transaction
from backend.modules.invoice.public import read_invoices, read_lemon_refresh_targets

from ..dao import invoice_archive_job_dao as jobs
from ..policy.invoice_archive_policy import archive_state, retry_capability
from ..vo.invoice_archive_vo import InvoiceArchiveList, InvoiceArchiveRow
from ..vo.matching_vo import Capability

logger = logging.getLogger(__name__)

LABELS = {"failed": "归档失败", "retrying": "等待重试", "waiting": "排队中"}
DENIED = "仅系统管理员可查看和处理发票自动归档"


def _utc(value):
    return value.isoformat(timespec="seconds") + "Z" if value else None


class InvoiceArchiveService:
    def __init__(self, engine, require_admin, *, enabled=False):
        self.engine, self.require_admin, self.enabled = engine, require_admin, enabled

    def list(self, query, actor):
        self.require_admin(actor, message=DENIED)
        with self.engine.connect() as connection:
            counts = jobs.count_states(connection)
            rows = jobs.page(connection, query.state, query.page, query.pageSize)
            invoices = {
                row["id"]: row for row in read_invoices(connection, [job["invoice_id"] for job in rows])
            }
        total = counts[query.state]
        return InvoiceArchiveList(
            enabled=self.enabled,
            notice=""
            if self.enabled
            else "自动归档未开启：比对通过的发票只登记排队，不会下载。"
            "在服务器 .env 设置 INVOICE_AUTO_ARCHIVE_ENABLED=true 并重启后开始处理。",
            counts=counts,
            rows=[self._row(job, invoices.get(job["invoice_id"], {})) for job in rows],
            total=total,
            page=query.page,
            pageSize=query.pageSize,
            pages=max(1, -(-total // query.pageSize)),
        )

    def retry(self, job_id, actor):
        """立即重新开始一轮；发票换版或比对失效由后台任务复核后跳过。"""
        self.require_admin(actor, message=DENIED)
        now = datetime.now(UTC).replace(tzinfo=None)
        with transaction(self.engine, "matching") as connection:
            job = jobs.get(connection, job_id, lock=True)
            if job is None:
                raise ApiError(404, "归档任务不存在，请刷新列表")
            allowed, reason = retry_capability(job, self.enabled)
            if not allowed:
                raise ApiError(409, reason)
            target = next(iter(read_lemon_refresh_targets(connection, [job["invoice_id"]])), None)
            if target is None or not target["current_version_id"]:
                raise ApiError(409, "发票已不存在或没有有效版本，不能重新归档")
            jobs.restart(connection, job_id, target["current_version_id"], "管理员已要求重新归档", now)
            job = jobs.get(connection, job_id)
            (invoice,) = read_invoices(connection, [job["invoice_id"]])
        logger.info("进项票重新归档，任务 %s，操作人 %s", job_id, actor)
        return self._row(job, invoice)

    def _row(self, job, invoice):
        state = archive_state(job)
        allowed, reason = retry_capability(job, self.enabled)
        issued = invoice.get("invoice_date")
        return InvoiceArchiveRow(
            id=str(job["id"]),
            invoiceId=str(job["invoice_id"]),
            number=invoice.get("invoice_no") or "",
            seller=invoice.get("seller_name") or "",
            date=issued.isoformat() if issued else None,
            state=state,
            stateLabel=LABELS[state],
            attempts=job["attempts"],
            reason=job["reason"],
            nextAttemptAt=_utc(job["next_attempt_at"]),
            updatedAt=_utc(job["updated_at"]),
            retry=Capability(allowed=allowed, reason=reason),
        )
