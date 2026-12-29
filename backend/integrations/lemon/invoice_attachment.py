"""两版云财务网页原件协议。临时链接与会话只在同一次读取中使用。"""

import re
import time
from urllib.parse import urlsplit

import httpx

from backend.core.errors import ApiError

MAX_BYTES = 10 * 1024 * 1024


def download_attachment(details, token, asid, invoice, professional):
    external = invoice["external_id"]
    if not external or not re.fullmatch(r"[1-9][0-9]{0,18}", external):
        raise ApiError(422, "发票来源编号无效，请重新同步")
    key = {"InvoiceId": int(external), "InvoiceType": invoice["invoice_type"]}
    with details.selected_session(token, asid) as (session, params):
        data = details.read(session, params, key)
        if (
            str(data.get("asId")) != asid
            or str(data.get("invoiceId")) != external
            or data.get("invoiceType") != key["InvoiceType"]
            or data.get("invoiceCategory") != 10080
            or data.get("number") != invoice["invoice_no"]
            or (data.get("code") or "") != (invoice["invoice_code"] or "")
            or type(data.get("isInvalid")) is not int
            or data["isInvalid"] != 0
        ):
            raise ApiError(409, "柠檬云票面身份或状态变化，请重新同步核实")
        file = _pdf(data, asid, external)
        host = "prolemondisk.ningmengyun.com" if professional else "lemondisk.ningmengyun.com"
        return file["fileName"], _download(session, file, host)


def _pdf(data, asid, external):
    files = data.get("attachFilesList")
    if not isinstance(files, list) or not files:
        raise ApiError(404, "柠檬云暂无原件附件")
    if data.get("attachFileCount") != len(files):
        raise ApiError(502, "柠檬云附件清单不完整")
    candidates = []
    for item in files:
        if not isinstance(item, dict) or not isinstance(item.get("fileName"), str):
            raise ApiError(502, "柠檬云附件信息不完整")
        if str(item.get("asId")) != asid or str(item.get("invId")) != external:
            raise ApiError(409, "柠檬云附件与原账套或发票不一致")
        if item["fileName"].lower().endswith(".pdf"):
            candidates.append(item)
    if len(candidates) != 1:
        raise ApiError(422, "缺少唯一 PDF 原件，请人工核实后上传")
    return candidates[0]


def _download(session, file, host):
    link, size = file.get("webDiskPath"), file.get("fileSize")
    if type(size) is not int or not 0 < size <= MAX_BYTES:
        raise ApiError(422, "发票附件大小无效或超过 10 MB")
    try:
        parsed = urlsplit(link) if isinstance(link, str) else None
        if not parsed or parsed.scheme != "https" or parsed.netloc != host or httpx.URL(link).host != host:
            raise ApiError(502, "柠檬云附件地址不符合当前账套版本")
        deadline = time.monotonic() + 60
        with session.stream(
            "GET", link, follow_redirects=False, headers={"Accept-Encoding": "identity"}
        ) as response:
            if response.status_code != 200:
                raise ApiError(502, f"柠檬云附件下载失败（HTTP {response.status_code}）")
            content = bytearray()
            for chunk in response.iter_raw(65536):
                if time.monotonic() > deadline or len(content) + len(chunk) > size:
                    raise ApiError(502, "柠檬云附件下载超时或大小异常")
                content.extend(chunk)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        # 上游异常可能带有签名 URL，禁止写入日志或任务原因。
        raise ApiError(502, "柠檬云附件地址或网络响应异常") from None
    if len(content) != size:
        raise ApiError(502, "柠檬云附件内容不完整")
    # 长度完整但格式不对，重新下载结果相同，须人工核实。
    if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-1024:]:
        raise ApiError(422, "柠檬云附件不是有效 PDF，请人工核实后上传")
    return bytes(content)
