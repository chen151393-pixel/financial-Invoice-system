"""自动归档仅接收票面可核实的 PDF，无法判断时保留人工上传入口。"""

import io
import re
from datetime import timedelta

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from backend.core.errors import ApiError

RETRY_DELAYS = (timedelta(minutes=1), timedelta(minutes=10), timedelta(hours=1))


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


def outcome(job, status, reason, now):
    attempts = job["attempts"] + 1
    retry = status == "failed" and attempts <= len(RETRY_DELAYS)
    return {
        "status": "pending" if retry else status,
        "reason": reason[:255],
        "attempts": attempts,
        "next_attempt_at": now + RETRY_DELAYS[attempts - 1] if retry else None,
    }
