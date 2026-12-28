"""发票文件批量上传：按发票号码找到比对通过的子采购单，保存到所属报关单的共享盘文件夹。

- 发票号码取自文件名中的数字串（数电票 20 位、旧版 8 位等），也可人工指定；识别不了或命中多张时不猜测归属；
- 只认已通过且复核有效的分配；作废、红冲或待复核的发票不归档；
- 发票分配到多张报关单时，每个报关单文件夹各存一份「发票_发票号码」；
- 同一发票在同一报关单只保留一份：内容相同视为已上传，内容不同拒绝覆盖；
- 只归档文件，不改变比对、收票进度与任务状态；
- 顺序：事务外读取并写共享盘 → 短事务登记。
"""

import base64
import binascii
import hashlib
import re
from datetime import datetime, timezone
from pathlib import PurePath

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.write_lock import transaction
from backend.integrations.contract_archive import document_filename
from backend.modules.invoice.public import invoices_by_number, lock_invoice
from backend.modules.source.public import declaration_archive_heads, line_declarations
from backend.modules.task.public import ecommerce_archive_heads, upload_targets

from ..dao import allocation_dao, invoice_archive_job_dao, invoice_file_dao
from ..policy.invoice_file_policy import CANCELLED
from ..vo.invoice_file_vo import InvoiceFileItem, InvoiceFileResult

# 文件名中可能是发票号码的数字串长度；开票时间等其他数字串查不到发票，不影响识别
NUMBER = re.compile(r"\d{8,20}")
MAX_BYTES = 10 * 1024 * 1024
SIGNATURES = ((b"%PDF-", ".pdf"), (b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"))


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _read(content):
    """返回 (文件字节, 扩展名, 不能归档的原因)；按文件头识别格式，不信任文件扩展名。"""
    try:
        data = base64.b64decode(content, validate=True)
    except (ValueError, binascii.Error):
        return None, None, "文件内容无法读取，请重新选择文件"
    extension = next((ext for signature, ext in SIGNATURES if data.startswith(signature)), None)
    if extension is None:
        return None, None, "仅支持 PDF、JPG、PNG 格式的发票"
    if len(data) > MAX_BYTES:
        return None, None, "单个文件不能超过 10 MB"
    return data, extension, ""


def _numbers(stem):
    """文件名中独立的 8–20 位数字串（前后不再紧跟数字）。"""
    return [match.group() for match in NUMBER.finditer(stem) if not _inside_longer(stem, match)]


def _inside_longer(text, match):
    before = match.start() > 0 and text[match.start() - 1].isdigit()
    after = match.end() < len(text) and text[match.end()].isdigit()
    return before or after


def _matches_scope(scope, ids, orders):
    return any(
        key in scope.lines
        and key in orders
        and scope.lines[key] == orders[key]["order_id"]
        and scope.contains(scope.lines[key], orders[key])
        for key in ids
    )


def _verify_archive(connection, scope, invoice, heads):
    """共享盘写入不占数据库事务，登记前核实票面、分配与本次目标仍一致。"""
    current = upload_targets(connection, scope.request, scope.line, lock=True)
    key = invoice["id"]
    lock_invoice(connection, key)
    rows = invoices_by_number(connection, [invoice["invoice_no"]], invoice_ids=[key])
    ids = allocation_dao.valid_confirmed_lines(connection, [key]).get(key, set())
    orders = line_declarations(connection, ids)
    field = "logistics_declaration_id" if scope.line == "ecommerce" else "customs_declaration_id"
    targets = {
        (scope.line, row[field])
        for row in orders.values()
        if row["business_line"] == scope.line and row[field]
    }
    if (
        not rows
        or rows[0]["status"] in CANCELLED
        or not _matches_scope(current, ids, orders)
        or targets != heads.keys()
    ):
        raise ApiError(409, "归档期间发票或比对结果已变化，未登记本次上传，请核实共享盘文件")


def archive_targets(connection, targets, logistics_scope):
    """手动上传与后台下载按同一套报关来源取目录，外贸、电商独立去重。"""
    trade = [o for o in targets if o["business_line"] == "trade"]
    unlinked = sorted({o["order_no"] for o in trade if o["customs_declaration_id"] is None})
    trade_ids = {o["customs_declaration_id"] for o in trade if o["customs_declaration_id"] is not None}
    facts = declaration_archive_heads(connection, trade_ids)
    if facts.keys() != trade_ids:
        raise ApiError(409, "外贸报关资料不完整，无法确定归档目录")
    heads = {("trade", key): head for key, head in facts.items()}
    ecommerce = {
        o["order_id"]: o["logistics_declaration_id"] for o in targets if o["business_line"] == "ecommerce"
    }
    if ecommerce:
        facts = ecommerce_archive_heads(connection, ecommerce, logistics_scope=logistics_scope)
        heads.update({("ecommerce", ecommerce[key]): head for key, head in facts.items()})
    return heads, unlinked


class InvoiceFileService:
    def __init__(self, engine, archive, *, logistics_scope=""):
        self.logistics_scope = logistics_scope
        self.engine, self.archive = engine, archive

    def upload(self, body, actor, *, line=None):
        if actor.startswith("service:"):
            raise ApiError(403, "服务身份只读，不能上传发票文件")
        if self.archive is None or not self.archive.configured(line):
            raise ApiError(503, "合同共享盘路径尚未配置，发票文件未保存")
        scope = None
        candidates = None
        if body.taskScope:
            try:
                with self.engine.connect() as connection:
                    scope = upload_targets(connection, body.taskScope, line)
                    line = scope.line
                    # 同一批只反查一次任务候选，逐文件仍复核有效分配。
                    candidates = allocation_dao.valid_invoices_for_lines(connection, scope.lines)
            except SQLAlchemyError:
                raise ApiError(503, "任务上传范围读取失败，请刷新后重试") from None
        return InvoiceFileResult(
            items=[self._one(item, actor, line, scope, candidates) for item in body.files]
        )

    def _one(self, item, actor, line, scope, candidates):
        result = {"filename": item.filename, "invoiceNumber": item.invoiceNo}
        content, extension, problem = _read(item.content)
        if problem:
            return InvoiceFileItem(**result, status="failed", reason=problem)
        numbers = [item.invoiceNo] if item.invoiceNo else _numbers(PurePath(item.filename).stem)
        try:
            with self.engine.connect() as connection:
                invoices = invoices_by_number(connection, numbers, invoice_ids=candidates)
                # 核实发票归属后，仍需取同一张票在本业务端的全部有效分配，保留跨柜归档。
                lines = allocation_dao.valid_confirmed_lines(connection, [row["id"] for row in invoices])
                orders = line_declarations(connection, set().union(*lines.values()))
                if line:
                    lines = {
                        key: [i for i in ids if i in orders and orders[i]["business_line"] == line]
                        for key, ids in lines.items()
                    }
                if scope:
                    lines = {key: ids for key, ids in lines.items() if _matches_scope(scope, ids, orders)}
        except SQLAlchemyError:
            raise ApiError(503, "发票或比对记录读取失败，请检查业务数据库") from None
        if not invoices:
            if scope:
                return InvoiceFileItem(
                    **result,
                    status="unmatched",
                    reason="当前任务范围内未匹配到已通过比对的进项发票，请核对或指定发票号码",
                )
            reason = (
                "未找到该发票号码，请确认发票已从柠檬云同步或导入"
                if item.invoiceNo
                else "未能从文件名识别发票号码，请指定发票号码后重新上传"
            )
            return InvoiceFileItem(**result, status="unmatched", reason=reason)
        found = sorted({row["invoice_no"] for row in invoices})
        if len(found) > 1:
            return InvoiceFileItem(
                **result,
                status="ambiguous",
                reason=f"文件名匹配到多张发票：{'、'.join(found)}，请指定发票号码",
            )
        result["invoiceNumber"] = found[0]
        cancelled = [CANCELLED[row["status"]] for row in invoices if row["status"] in CANCELLED]
        if len(cancelled) == len(invoices):
            return InvoiceFileItem(**result, status="not_ready", reason=f"发票已{cancelled[0]}，不归档")
        usable = [row for row in invoices if lines.get(row["id"]) and row["status"] not in CANCELLED]
        if len(usable) > 1:
            return InvoiceFileItem(
                **result,
                status="ambiguous",
                reason="该号码对应多张已比对通过的发票（不同账套或发票代码），请联系管理员核对",
            )
        if not usable:
            return InvoiceFileItem(
                **result,
                status="not_ready",
                reason="该发票尚未比对通过或分配待复核，比对通过后再上传",
            )
        invoice = usable[0]
        targets = [orders[line_id] for line_id in sorted(lines[invoice["id"]]) if line_id in orders]
        try:
            with self.engine.connect() as connection:
                heads, unlinked = archive_targets(connection, targets, self.logistics_scope)
        except ApiError as error:
            return InvoiceFileItem(**result, status="not_ready", reason=error.message)
        except SQLAlchemyError:
            raise ApiError(503, "发票归档来源读取失败，请检查业务数据库") from None
        if not heads:
            reason = f"子采购单{'、'.join(unlinked)}尚未关联报关单，无法确定归档文件夹"
            return InvoiceFileItem(**result, status="not_ready", reason=reason)
        return self.save(invoice, heads, content, extension, item.filename, actor, unlinked, scope=scope)

    def save(self, invoice, heads, content, extension, original, actor, unlinked, *, scope=None, verify=None):
        result = {"filename": original, "invoiceNumber": invoice["invoice_no"]}
        digest = hashlib.sha256(content).hexdigest()
        try:
            with self.engine.connect() as connection:
                if verify:
                    verify(connection)
                existing = {
                    target: invoice_file_dao.get(connection, invoice["id"], target) for target in heads
                }
        except SQLAlchemyError:
            raise ApiError(503, "发票文件记录读取失败，请检查业务数据库") from None
        paths, conflicts, written = [], [], {}
        for target, head in sorted(heads.items()):
            row = existing[target]
            if row:
                if row["sha256"] == digest:
                    paths.append(row["archive_path"])
                else:
                    conflicts.append(head["record_no"])
                continue
            try:
                filename = document_filename("发票", invoice["invoice_no"], extension=extension)
                save = self.archive.save_ecommerce if target[0] == "ecommerce" else self.archive.save_file
                written[target] = save(head, filename, content)
            except ApiError as error:
                # 后台归档按错误类别决定重试或转人工，不能只留下文字原因。
                if verify:
                    raise
                return InvoiceFileItem(**result, status="failed", reason=error.message, archivePaths=paths)
        try:
            with transaction(self.engine, None if verify else "matching") as connection:
                if verify:
                    verify(connection)
                if scope:
                    _verify_archive(connection, scope, invoice, heads)
                now = _now()
                for target, (path, name) in written.items():
                    row = invoice_file_dao.get(connection, invoice["id"], target, lock=True)
                    if row:
                        if row["sha256"] != digest:
                            conflicts.append(heads[target]["record_no"])
                        else:
                            paths.append(row["archive_path"])
                        continue
                    invoice_file_dao.insert_file(
                        connection,
                        {
                            "invoice_id": invoice["id"],
                            "customs_declaration_id": target[1] if target[0] == "trade" else None,
                            "logistics_declaration_id": target[1] if target[0] == "ecommerce" else None,
                            "invoice_no": invoice["invoice_no"],
                            "original_filename": original[:255],
                            "filename": name,
                            "sha256": digest,
                            "archive_path": path,
                            "uploaded_by": actor,
                        },
                        now,
                    )
                    paths.append(path)
                if not verify and not conflicts:
                    # 人工补齐后让失败任务重新核对，归档记录齐全即转为已归档，不再留在失败列表。
                    invoice_archive_job_dao.restart_failed(connection, invoice["id"], now)
        except ApiError as error:
            if not scope or error.status != 409:
                raise
            return InvoiceFileItem(**result, status="conflict", reason=error.message, archivePaths=paths)
        except IntegrityError:
            if verify:
                raise ApiError(503, "该发票文件正在被同时上传，将重新核对") from None
            return InvoiceFileItem(
                **result, status="conflict", reason="该发票文件正在被同时上传，请刷新后核对"
            )
        except SQLAlchemyError:
            raise ApiError(
                503, "文件已保存到共享盘，但记录保存失败；请重新上传，同内容文件不会重复覆盖"
            ) from None
        note = f"；子采购单{'、'.join(unlinked)}尚未关联报关单，未归档" if unlinked else ""
        if conflicts:
            return InvoiceFileItem(
                **result,
                status="conflict",
                reason=f"报关单{'、'.join(sorted(conflicts))}已有该发票的不同文件，未覆盖；如需更换请联系管理员核对{note}",
                archivePaths=paths,
            )
        if not written:
            reason = "已上传过相同文件"
        elif len(paths) > 1:
            reason = f"已保存到 {len(paths)} 个报关单文件夹"
        else:
            reason = "已保存到共享盘"
        return InvoiceFileItem(**result, status="saved", reason=reason + note, archivePaths=paths)
