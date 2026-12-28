"""同事务登记比对结果，提交后串行下载并复用人工上传的共享盘写入和文件台账。"""

import logging
from datetime import UTC, datetime

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.scheduled_worker import ScheduledWorker
from backend.core.write_lock import transaction
from backend.modules.invoice.public import read_lemon_attachment_source, read_lemon_refresh_targets
from backend.modules.source.public import line_declarations

from ..dao import allocation_dao, invoice_file_dao
from ..dao import invoice_archive_job_dao as jobs
from ..policy.invoice_archive_policy import CHANGED_CODE, needs_manual, outcome, verify_number
from .invoice_file_service import archive_targets

logger = logging.getLogger(__name__)


def _now():
    return datetime.now(UTC).replace(tzinfo=None)


def queue_invoice_archives(connection, event):
    valid = allocation_dao.valid_confirmed_lines(connection, event.invoice_ids)
    if not valid:
        return
    now = _now()
    for row in read_lemon_refresh_targets(connection, sorted(valid)):
        if row["source"] not in ("lemon_open2", "lemon_professional") or not row["current_version_id"]:
            continue
        jobs.enqueue(
            connection,
            row["id"],
            {
                "version_id": row["current_version_id"],
                "status": "pending",
                "attempts": 0,
                "next_attempt_at": now,
                "reason": "",
            },
            now,
        )


class InvoiceArchiveWorker(ScheduledWorker):
    lock_prefix, thread_name, log_name = "invoice-archive", "invoice-archive", "invoice_archive"

    def __init__(self, files, attachments):
        super().__init__(files.engine)
        self.files, self.attachments = files, attachments

    def _consume(self):
        with self.engine.connect() as connection:
            pending = jobs.due(connection, _now())
        for job in pending:
            if self.stopping.is_set():
                break
            self._process(job)

    def _process(self, job):
        try:
            status, reason = self._archive(job)
        except ApiError as error:
            status, reason = "failed" if needs_manual(error) else "retry", error.message
        except SQLAlchemyError:
            # 数据库故障期间不确认消费，恢复后按同一任务重新读取。
            logger.error("进项票归档数据库查询失败，任务 %s", job["id"])
            return
        except Exception as error:  # noqa: BLE001 -- 单个损坏文件不应阻塞后续任务，禁止记录上游正文
            logger.error("进项票归档异常，任务 %s，类型 %s", job["id"], type(error).__name__)
            status, reason = "retry", "自动归档异常，将自动重试；持续出现请联系管理员或手动上传"
        now = _now()
        values = outcome(job, status, reason, now)
        with transaction(self.engine, "matching") as connection:
            jobs.finish(connection, job, values, now)
        if status in ("failed", "retry"):
            logger.warning(
                "进项票自动归档未完成，任务 %s，第 %s 次，状态 %s",
                job["id"],
                values["attempts"],
                values["status"],
            )

    def _snapshot(self, connection, job):
        key = job["invoice_id"]
        if not jobs.current(connection, job):
            return None
        lines = allocation_dao.valid_confirmed_lines(connection, [key]).get(key)
        invoice = read_lemon_attachment_source(connection, key)
        if not lines or not invoice or invoice["current_version_id"] != job["version_id"]:
            return None
        orders = line_declarations(connection, lines)
        heads, unlinked = archive_targets(connection, orders.values(), self.files.logistics_scope)
        if not heads or unlinked or orders.keys() != lines:
            raise ApiError(409, "有效分配的报关目录不完整，请核实关联")
        return invoice, orders, heads

    def _archive(self, job):
        with self.engine.connect() as connection:
            snapshot = self._snapshot(connection, job)
            if snapshot is None:
                return "skipped", "发票版本或有效比对已变化"
            invoice, _, heads = snapshot
            if all(invoice_file_dao.get(connection, invoice["id"], target) for target in heads):
                return "saved", "关联报关单已有归档记录"
        if not self.files.archive:
            raise ApiError(503, "对应业务的共享盘尚未配置")
        # 共享盘断开时会持续重试，先确认目录可用，避免每轮都登录柠檬云并重复下载。
        for line in sorted({line for line, _ in heads}):
            self.files.archive.ensure_available(line)
        original, content = self.attachments.download(invoice)
        verify_number(content, invoice)

        def verify(connection):
            if self._snapshot(connection, job) != snapshot:
                raise ApiError(409, "发票、分配或目录已变化，未登记原件，将重新核实", code=CHANGED_CODE)

        result = self.files.save(
            invoice, heads, content, ".pdf", original, "柠檬云自动归档", [], verify=verify
        )
        return ("saved" if result.status == "saved" else "failed"), result.reason
