"""海关回执用例：导入（解析 → 保存/换版 → 比对）、列表查询与重新匹配。

文件解析在事务外完成；写入只涉及 review 自己的回执表，与海关审核共用账本锁，防止导入换版与双审核放行交错。
NS 报关单经 source 公开门面在同一连接中只读获取。
"""

import math
from datetime import UTC, datetime

from sqlalchemy.exc import SQLAlchemyError

from backend.core import write_lock
from backend.core.errors import ApiError
from backend.core.search_terms import search_terms
from backend.modules.identity.public import actor_names
from backend.modules.source.public import (
    customs_origins_by_number,
    declaration_refs_by_number,
    declarations_by_number,
)

from ..dao import customs_approval_dao
from ..dao import customs_receipt_dao as dao
from ..mapper.customs_receipt_mapper import consignee, import_source, receipt
from ..policy.customs_match_policy import (
    DIFFERENCE_KINDS,
    LOGISTICS_STATUS_LABELS,
    STATUS_LABELS,
    compare,
    compare_logistics,
    difference_kinds,
)
from ..policy.customs_origin_policy import (
    apply_origin,
    ecommerce_title,
    receipt_origin,
    shared_pending,
    title_visible,
)
from ..vo.customs_import_vo import CustomsTitles
from ..vo.customs_receipt_vo import (
    CustomsCounts,
    CustomsImportHistory,
    CustomsImportResult,
    CustomsReceiptList,
    ImportedDeclaration,
    RematchResult,
)
from .approval_progress_reader import read_progress
from .customs_approval_service import approval_views, approved_receipt_ids, logistics_approval_views
from .customs_receipt_parser import parse
from .ecommerce_basis_service import invalidate_changed
from .ecommerce_review_reader import task_progresses

STATUS_FILTERS = {
    "all": (),
    "matched": ("matched", "split_matched"),
    "different": ("different",),
    "ns_missing": ("ns_missing", "ns_duplicate"),
    "approved": (),
}
# 差异类型：数量、单位、总价不一致及品名缺行，一张回执可同时出现在多类中。
KIND_FILTERS = tuple(DIFFERENCE_KINDS)
RESULT_LABELS = {"created": "新增", "replaced": "已更新", "unchanged": "内容未变"}
REMATCH_BATCH = 200


def _now():
    return datetime.now(UTC).replace(tzinfo=None)


def _require_operator(owner):
    if owner.startswith("service:"):
        raise ApiError(403, "服务身份只读，不能导入或重新匹配海关回执")


def _match_values(ns_by_number, number, items, now, origin=None, logistics=None):
    """一次比对：外贸比 NS 报关单，电商比物流来源快照，来源待核实不自动选一张。"""
    if origin and origin["businessLine"] == "ecommerce" and origin["sourceSystem"] != "ambiguous":
        source = (logistics or {}).get(origin["sourceId"])
        status, ns_id, result = compare_logistics([source] if source else [], items)
    elif origin and origin["sourceSystem"] == "ambiguous":
        status, ns_id = "ns_duplicate", None
        result = {
            "groups": [],
            "note": origin["sourceReason"] or "同一报关单号存在多份来源，不能自动确定归属",
        }
    else:
        status, ns_id, result = compare(ns_by_number.get(number, []), items)
    if origin:
        result = {**result, **origin}
    return {
        "ns_declaration_id": ns_id,
        "match_status": status,
        "match_result": result,
        "matched_at": now,
        **difference_kinds(result),
    }


def _logistics_sources(connection, origins, reader):
    """按已识别的物流来源主键批量取快照；未注入读取器时按尚未接入处理。"""
    if reader is None:
        return {}
    ids = [origin["sourceId"] for origin in origins.values() if origin["sourceSystem"] == "logistics"]
    return reader(connection, [value for value in ids if value]) if ids else {}


def _changed(head, match):
    """保存的比对结论与本次结果是否不同（比对时间不算变化）。"""
    return any(head[key] != value for key, value in match.items() if key != "matched_at")


def refresh_matches(engine, *, origin_reader=None, logistics_reader=None):
    """后台计算调用：按当前来源与比对规则刷新全部回执的保存结论，只写有变化的回执。

    列表逐行实时比对，但概况计数与状态筛选读取保存的结论；来源同步或规则升级后由此保持一致。
    返回更新的回执张数。
    """
    with engine.connect() as connection:
        targets = [row["id"] for row in dao.ids(connection)]
    changed = 0
    for start in range(0, len(targets), REMATCH_BATCH):
        with write_lock.transaction(engine) as connection:
            changed += _rematch_batch(
                connection,
                targets[start : start + REMATCH_BATCH],
                _now(),
                only_changed=True,
                origin_reader=origin_reader,
                logistics_reader=logistics_reader,
            )
    return changed


def _rematch_batch(
    connection, receipt_ids, now, *, only_changed=False, origin_reader=None, logistics_reader=None
):
    heads = dao.ids(connection, receipt_ids, lock=True)
    full = dao.heads_by_numbers(connection, [head["declaration_no"] for head in heads])
    lines = dao.current_lines(connection, [head["id"] for head in heads])
    ns_by_number = declarations_by_number(connection, [head["declaration_no"] for head in heads])
    origins = (origin_reader or customs_origins_by_number)(
        connection, [head["declaration_no"] for head in heads]
    )
    logistics = _logistics_sources(connection, origins, logistics_reader)
    changed = 0
    for head in heads:
        match = _match_values(
            ns_by_number,
            head["declaration_no"],
            lines[head["id"]],
            now,
            receipt_origin(head["title_name"], origins[head["declaration_no"]]),
            logistics,
        )
        if only_changed and not _changed(full[head["declaration_no"]], match):
            continue
        dao.update_head(connection, head["id"], match, now)
        changed += 1
    return changed


class CustomsReceiptService:
    def __init__(
        self,
        engine,
        *,
        task_reader=None,
        events=None,
        title_reader=None,
        origin_reader=None,
        logistics_reader=None,
    ):
        self.engine = engine
        self.task_reader = task_reader
        self.events = events
        self.title_reader = title_reader
        self.origin_reader = origin_reader or customs_origins_by_number
        # 电商来源明细读取（物流快照）；未注入时按电商比对尚未接入处理。
        self.logistics_reader = logistics_reader

    def titles(self, search="", *, business_line=None):
        self._require_engine()
        if self.title_reader is None:
            raise ApiError(503, "柠檬云抬头选项未配置，请联系管理员")
        try:
            titles = self.title_reader()
        except SQLAlchemyError:
            raise ApiError(503, "抬头选项读取失败，请稍后重试") from None
        if business_line:
            titles = [row for row in titles if title_visible(row["name"], business_line)]
        term = search.strip().casefold()
        return CustomsTitles(
            items=[row for row in titles if term in row["name"].casefold() or term in row["id"]]
        )

    def resolve_title(self, title_id, *, business_line=None):
        if not title_id.strip():
            raise ApiError(422, "请选择这批海关回执所属抬头")
        title = next((row for row in self.titles().items if row.id == title_id), None)
        if title is None:
            raise ApiError(422, "所选抬头不在柠檬云授权账套中，请刷新后重新选择")
        # 与抬头下拉同一口径，防止绕过页面以另一端抬头导入。
        if business_line and not title_visible(title.name, business_line):
            raise ApiError(403, "所选抬头不属于当前业务端，请切换业务端或重新选择抬头")
        return title.model_dump()

    def _require_engine(self):
        if self.engine is None:
            raise ApiError(503, "业务数据库未配置")

    def import_file(self, body, owner):
        _require_operator(owner)
        self._require_engine()
        title = self.resolve_title(body.titleId) if body.titleId else None
        parsed = parse(body.filename, body.content)
        now = _now()
        try:
            with write_lock.transaction(self.engine) as connection:
                return self.save_parsed(connection, parsed, body.filename, owner, now, title)
        except SQLAlchemyError:
            raise ApiError(503, "海关回执保存失败，请检查业务数据库及迁移状态") from None

    def save_parsed(self, connection, parsed, filename, owner, now, title=None):
        """复用同步入库规则；异步作业将回执与完成结果放在同一事务中提交。"""
        outcomes = self._save(connection, parsed["declarations"], filename, owner, now, title)
        if self.events is not None:
            # 局部导入避免 public 门面加载其他 review 服务时形成初始化环。
            from ..public import CustomsReceiptsSaved

            changed = [o.declarationNo for o in outcomes if o.result == "replaced"]
            for start in range(0, len(changed), REMATCH_BATCH):
                invalidate_changed(connection, changed[start : start + REMATCH_BATCH], self.events)
            self.events.publish(
                connection,
                CustomsReceiptsSaved(
                    consignees=tuple(declaration["consignee"] for declaration in parsed["declarations"]),
                    saved_at=now,
                ),
            )
        counts = {key: sum(1 for o in outcomes if o.result == key) for key in RESULT_LABELS}
        return CustomsImportResult(
            titleId=title["id"] if title else "",
            titleName=title["name"] if title else "",
            fileName=filename,
            rows=parsed["rows"],
            columns=parsed["columns"],
            ignoredColumns=parsed["ignored"],
            declarations=outcomes,
            **counts,
        )

    def _save(self, connection, declarations, filename, owner, now, title=None):
        numbers = [d["declaration_no"] for d in declarations]
        heads = dao.heads_by_numbers(connection, numbers, lock=True)
        ns_by_number = declarations_by_number(connection, numbers)
        origins = self.origin_reader(connection, numbers)
        logistics = _logistics_sources(connection, origins, self.logistics_reader)
        outcomes = []
        for declaration in declarations:
            number = declaration["declaration_no"]
            head = heads.get(number)
            if head and title and head["title_id"] and head["title_id"] != title["id"]:
                raise ApiError(409, f"报关单 {number} 已属于抬头「{head['title_name']}」，本文件未导入")
            title_name = title["name"] if title else head["title_name"] if head else None
            origin = receipt_origin(title_name, origins[number])
            match = _match_values(ns_by_number, number, declaration["lines"], now, origin, logistics)
            title_changed = bool(title and head and head["title_id"] != title["id"])
            if head and head["content_sha256"] == declaration["content_sha256"] and not title_changed:
                result, revision = "unchanged", head["revision"]
                dao.update_head(connection, head["id"], match, now)
            else:
                values = {
                    "title_id": title["id"] if title else head["title_id"] if head else None,
                    "title_name": title_name,
                    "content_sha256": declaration["content_sha256"],
                    "export_date": declaration["export_date"],
                    "consignee": declaration["consignee"],
                    "file_name": filename,
                    "imported_by": owner,
                    "imported_at": now,
                    **match,
                }
                if head:
                    result, revision = "replaced", head["revision"] + 1
                    dao.update_head(connection, head["id"], {**values, "revision": revision}, now)
                    receipt_id = head["id"]
                else:
                    result, revision = "created", 1
                    receipt_id = dao.insert_head(
                        connection, {**values, "declaration_no": number, "revision": revision}, now
                    )
                dao.insert_lines(connection, receipt_id, revision, declaration["lines"], now)
            saved = {
                "consignee": declaration["consignee"] if result != "unchanged" else head["consignee"],
                "ns_declaration_id": match["ns_declaration_id"],
            }
            labels = LOGISTICS_STATUS_LABELS if origin["businessLine"] == "ecommerce" else STATUS_LABELS
            outcomes.append(
                ImportedDeclaration(
                    declarationNo=number,
                    itemCount=len(declaration["lines"]),
                    result=result,
                    resultLabel=RESULT_LABELS[result],
                    status=match["match_status"],
                    statusLabel=origin["sourceLabel"]
                    if shared_pending(title_name, origin)
                    else labels[match["match_status"]],
                    consignee=consignee(saved, match["match_result"].get("nsRecordNo", "")),
                )
            )
        return outcomes

    def browse(self, query):
        self._require_engine()
        filters = {
            "contracts": search_terms(query.contractNo),
            "title_id": query.titleId,
            "exact_number": query.exactDeclarationNo,
            "numbers": search_terms(query.declarationNo),
            "name": query.name.strip(),
            "consignee": query.consignee.strip(),
            "export_from": query.exportFrom,
            "export_to": query.exportTo,
        }
        try:
            with self.engine.connect() as connection:
                # 审核、回执和任务必须来自同一读视图。
                if connection.dialect.name == "mysql":
                    connection = connection.execution_options(isolation_level="REPEATABLE READ")
                sources = {}

                def read_origins(numbers):
                    missing = set(numbers) - sources.keys()
                    if missing:
                        sources.update(self.origin_reader(connection, sorted(missing)))
                    return {number: sources[number] for number in numbers}

                if query.businessLine in ("trade", "ecommerce"):
                    scope = dao.scope_heads(connection, filters)
                    origins = read_origins([row["declaration_no"] for row in scope])
                    visible, pending = [], []
                    for row in scope:
                        number = row["declaration_no"]
                        origin = receipt_origin(row["title_name"], origins[number])
                        if shared_pending(row["title_name"], origin):
                            # 来源刚变化、后台尚未重算时，也要移出一致/差异筛选。
                            if row["match_status"] not in STATUS_FILTERS["ns_missing"]:
                                pending.append(number)
                        elif origin["businessLine"] != query.businessLine:
                            continue
                        visible.append(number)
                    filters["business_numbers"] = visible
                    filters["pending_numbers"] = pending
                    titles = {row["title_name"] for row in scope}
                else:
                    titles = dao.linked_titles(connection)
                filters["conflicting_titles"] = sorted(title for title in titles if ecommerce_title(title))
                counts, kinds = dao.distribution_counts(connection, filters, KIND_FILTERS)
                items = dao.item_count(connection, filters) if counts else 0
                approved_ids = (
                    approved_receipt_ids(
                        connection, filters, read_origins=read_origins, logistics_reader=self.logistics_reader
                    )
                    if counts
                    else []
                )
                statuses = STATUS_FILTERS[query.status]
                if query.status == "approved":
                    page_total = None if query.difference else len(approved_ids)
                elif query.difference:
                    page_total = kinds[query.difference] if not statuses or "different" in statuses else 0
                else:
                    page_total = (
                        sum(counts.get(status, 0) for status in statuses)
                        if statuses
                        else sum(counts.values())
                    )
                total, heads = dao.page(
                    connection,
                    filters,
                    statuses,
                    (query.page - 1) * query.pageSize,
                    query.pageSize,
                    kind=query.difference or None,
                    approved_ids=approved_ids if query.status == "approved" else None,
                    total=page_total,
                )
                lines = dao.current_lines(connection, [head["id"] for head in heads])
                read_origins([head["declaration_no"] for head in heads])
                origins = {
                    head["declaration_no"]: receipt_origin(
                        head["title_name"], sources[head["declaration_no"]]
                    )
                    for head in heads
                }
                logistics = _logistics_sources(connection, origins, self.logistics_reader)
                other_heads = [
                    h for h in heads if origins[h["declaration_no"]]["businessLine"] != "ecommerce"
                ]
                receipts = {head["declaration_no"]: head for head in other_heads}
                refs = declaration_refs_by_number(
                    connection, [number for number in receipts if origins[number]["sourceSystem"] == "ns"]
                )
                history = customs_approval_dao.for_receipts(connection, [head["id"] for head in heads])
                progress = read_progress(
                    connection,
                    {head["id"]: (head["declaration_no"], None) for head in other_heads},
                    self.task_reader,
                    refs=refs,
                    receipts=receipts,
                    approvals=history,
                )
                views = []
                approvals = approval_views(connection, other_heads, lines, refs=refs, history=history)
                ecommerce_heads = [
                    head for head in heads if origins[head["declaration_no"]]["businessLine"] == "ecommerce"
                ]
                ecommerce_views = logistics_approval_views(
                    ecommerce_heads, lines, origins, logistics, history
                )
                ecommerce_progress = task_progresses(
                    connection,
                    ecommerce_views,
                    {head["id"]: origins[head["declaration_no"]] for head in ecommerce_heads},
                    self.task_reader,
                )
                for head in heads:
                    origin = origins[head["declaration_no"]]
                    ecommerce = origin["businessLine"] == "ecommerce"
                    if ecommerce:
                        # 缺少物流来源时也按电商口径构建待核实视图，不读取同号外贸审核。
                        view = ecommerce_views[head["id"]][0]
                        current = dict(head)
                    else:
                        view, ns_id, _, status, result = approvals[head["id"]]
                        current = dict(
                            head, ns_declaration_id=ns_id, match_status=status, match_result=result
                        )
                    pending = shared_pending(head["title_name"], origin)
                    if ecommerce or origin["sourceSystem"] == "ambiguous" or pending:
                        # 电商比对本轮接入：明细取回执当前版本，来源取物流快照，与保存结论口径一致。
                        current.update(
                            _match_values(
                                {},
                                head["declaration_no"],
                                lines[head["id"]],
                                head["matched_at"],
                                origin,
                                logistics,
                            )
                        )
                    item = receipt(current, lines[head["id"]], view)
                    item = item.model_copy(update=origin)
                    if origin["sourceSystem"] != "logistics":
                        item.approval = apply_origin(item.approval, origin, current["ns_declaration_id"])
                    item.approvalProgress = (
                        None if pending or origin["sourceSystem"] == "ambiguous" else progress.get(head["id"])
                    )
                    if ecommerce:
                        # 业务线已知但来源未就绪时，保留电商双审进度，禁止提交。
                        item.approvalProgress = ecommerce_progress[head["id"]]
                        if view.approved and item.approvalProgress.status == "no_task":
                            item.approval = view.model_copy(
                                update={
                                    "allowed": True,
                                    "reason": item.approvalProgress.reason,
                                }
                            )
                        item.statusLabel = LOGISTICS_STATUS_LABELS.get(item.status, item.statusLabel)
                        item.statusNote = item.approval.reason
                    elif pending or origin["sourceSystem"] == "ambiguous":
                        item.statusLabel = origin["sourceLabel"]
                        item.statusNote = origin["sourceReason"]
                    views.append(item)
        except SQLAlchemyError:
            raise ApiError(503, "海关回执读取失败，请检查业务数据库及迁移状态") from None
        return CustomsReceiptList(
            items=views,
            counts=CustomsCounts(
                receipts=sum(counts.values()),
                items=items,
                # 明细一致含拆行/合并一致，与 status=matched 筛选范围相同；splitMatched 为其中拆行部分
                matched=counts.get("matched", 0) + counts.get("split_matched", 0),
                splitMatched=counts.get("split_matched", 0),
                different=counts.get("different", 0),
                nsMissing=counts.get("ns_missing", 0) + counts.get("ns_duplicate", 0),
                approved=len(approved_ids),
                quantityMismatch=kinds["quantity_mismatch"],
                unitMismatch=kinds["unit_mismatch"],
                totalMismatch=kinds["total_mismatch"],
                lineMissing=kinds["line_missing"],
            ),
            total=total,
            page=query.page,
            pageSize=query.pageSize,
            pages=max(1, math.ceil(total / query.pageSize)),
        )

    def import_history(self, page=1, page_size=5):
        """只读导入来源记录；不受主列表筛选影响，不重算比对或审核。"""
        self._require_engine()
        try:
            with self.engine.connect() as connection:
                if connection.dialect.name == "mysql":
                    connection = connection.execution_options(isolation_level="REPEATABLE READ")
                total, rows = dao.import_history(connection, page, page_size)
                names = actor_names(connection, [row["imported_by"] for row in rows])
                items = [import_source(row, names) for row in rows]
        except SQLAlchemyError:
            raise ApiError(503, "导入记录暂时无法读取，请稍后重试") from None
        return CustomsImportHistory(
            items=items,
            total=total,
            page=page,
            pageSize=page_size,
            pages=max(1, math.ceil(total / page_size)),
        )

    def rematch(self, body, owner):
        """按当前 NS 报关单重新比对；不改动回执内容与版本。"""
        _require_operator(owner)
        self._require_engine()
        try:
            with self.engine.connect() as connection:
                targets = dao.ids(connection, body.ids or None)
            if body.ids and len(targets) != len(body.ids):
                raise ApiError(404, "部分海关回执不存在，请刷新列表")
            # 分批短事务，避免全部重新匹配长时间占用账本锁。
            for start in range(0, len(targets), REMATCH_BATCH):
                batch = [row["id"] for row in targets[start : start + REMATCH_BATCH]]
                with write_lock.transaction(self.engine) as connection:
                    _rematch_batch(
                        connection,
                        batch,
                        _now(),
                        origin_reader=self.origin_reader,
                        logistics_reader=self.logistics_reader,
                    )
        except SQLAlchemyError:
            raise ApiError(503, "重新匹配失败，请检查业务数据库及迁移状态") from None
        return RematchResult(rematched=len(targets))
