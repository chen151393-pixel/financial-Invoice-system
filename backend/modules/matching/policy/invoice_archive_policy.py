"""自动归档仅接收票面可核实的 PDF，并区分“等恢复后重试”与“须人工处理”。

只有票面、附件或归档资料本身的问题才终止；网络、柠檬云、共享盘、绑定授权及未预期异常都会持续重试，
避免中断期间比对通过的发票永久漏存。
"""

import io
import re
from datetime import timedelta

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from backend.core.errors import ApiError

# 前两次较快重试以跨过短暂抖动，之后每小时一次直到成功。
QUICK_RETRIES = (timedelta(minutes=1), timedelta(minutes=10))
RETRY_INTERVAL = timedelta(hours=1)
# 登记前复核到分配或目录变化时使用：下一轮按最新数据重新判断，不算发票本身的问题。
CHANGED_CODE = "archive_changed"
FINAL_STATUSES = frozenset({404, 409, 422})


def verify_number(content, invoice):
    try:
        pdf = PdfReader(io.BytesIO(content))
        if pdf.is_encrypted or not pdf.pages:
            raise ApiError(422, "发票 PDF 无可读页面，请人工核实")
        text = pdf.pages[0].extract_text()
    except (PyPdfError, ValueError, KeyError, IndexError, TypeError, OSError, RecursionError):
        raise ApiError(422, "发票 PDF 无法读取，请人工核实") from None
    # 保留数字串边界，避免把短票号误识别成其他长编号的一部分。
    numbers = set(re.findall(r"[0-9]+", text))
    if invoice["invoice_no"] not in numbers or (
        invoice["invoice_code"] and invoice["invoice_code"] not in numbers
    ):
        raise ApiError(422, "PDF 票号或发票代码与当前发票不符，请人工核实")


def needs_manual(error):
    """重试也不会改变结果的问题。带 code 的 409 表示账本忙、行锁冲突或数据刚变化，仍可重试。"""
    return error.status in FINAL_STATUSES and error.code is None


def outcome(job, status, reason, now):
    """status：saved、skipped、failed 为终态；retry 保持等待并安排下一次。"""
    attempts = job["attempts"] + 1
    retry = status == "retry"
    delay = QUICK_RETRIES[attempts - 1] if attempts <= len(QUICK_RETRIES) else RETRY_INTERVAL
    return {
        "status": "pending" if retry else status,
        "reason": reason[:255],
        "attempts": attempts,
        "next_attempt_at": now + delay if retry else None,
    }


def archive_state(job):
    """页面展示的状态：failed 须人工处理，retrying 等待下次重试，waiting 尚未处理。"""
    if job["status"] == "pending":
        return "retrying" if job["attempts"] else "waiting"
    return job["status"]


def retry_capability(job, enabled):
    """(是否允许重新归档, 原因)；页面展示与提交时复核共用。"""
    if not enabled:
        return False, "自动归档未开启，请先在服务器 .env 开启并重启"
    state = archive_state(job)
    if state == "waiting":
        return False, "已在排队，等待后台处理"
    if state not in ("failed", "retrying"):
        return False, "该任务已结束，无需重新归档"
    return True, "立即重新下载并归档"
