"""海关审核：当前来源重比对、不可变版本校验、逐张事务与双审核放行。"""

import hashlib
from datetime import UTC, datetime

from sqlalchemy.exc import SQLAlchemyError

from backend.core import write_lock
from backend.core.errors import ApiError
from backend.modules.source.public import (
    customs_origins_by_number,
    declaration_refs_by_number,
    declarations_by_number,
    declarations_from_refs,
    digest,
    logistics_basis_versions,
    logistics_invoicing_issues_by_ids,
    snapshot,
    snapshots_for_digest,
)

from ..dao import customs_approval_dao, customs_receipt_dao
from ..policy.customs_match_policy import AUTO_RULE, auto_review, compare, compare_logistics
from ..policy.customs_origin_policy import approval_origin_reason, receipt_origin
from ..policy.ecommerce_invoicing_policy import ecommerce_invoicing_reason
from ..public import EcommerceApproved, EcommerceReceiptLine
from ..vo.customs_receipt_vo import CustomsApproval, CustomsApproveOutcome, CustomsApproveResult
from .task_release_service import release_if_ready


def approved_receipt_ids(connection, filters, *, read_origins, logistics_reader=None):
    """批量核对当前来源，沿用双审进度的版本口径；不把历史审核计入概况或分页。"""
    candidates = customs_receipt_dao.approval_candidates(connection, filters)
    numbers = [row["declaration_no"] for row in candidates]
    refs = declaration_refs_by_number(connection, numbers)
    origins = read_origins(numbers)
    approved = set()
    logistics_ids = {
        origin["sourceId"] for origin in origins.values() if origin["sourceSystem"] == "logistics"
    }
    logistics = logistics_reader(connection, logistics_ids) if logistics_reader and logistics_ids else {}
    for row in candidates:
        origin = receipt_origin(row["title_name"], origins[row["declaration_no"]])
        if origin["sourceSystem"] == "logistics":
            source = logistics.get(origin["sourceId"])
            if (
                source
                and row["customs_declaration_id"] == origin["sourceId"]
                and source["contentSha256"] == row["source_sha256"]
            ):
                approved.add(row["id"])
            continue
        if (row.get("match_result") or {}).get("sourceSystem", "ns") not in {"ns", "unresolved"}:
            continue
        matches = refs.get(row["declaration_no"], [])
        if (
            not approval_origin_reason(origin, row["customs_declaration_id"])
            and len(matches) == 1
            and matches[0]["id"] == row["customs_declaration_id"]
            and matches[0]["content_sha256"]
            and matches[0]["content_sha256"] == row["source_sha256"]
        ):
            approved.add(row["id"])
    return sorted(approved)


def approval_view(connection, head, rows):
    """列表与提交共用当前 NS 比对，过期的历史比对结论不能作为准入条件。"""
    candidates = declarations_by_number(connection, [head["declaration_no"]])
    status, declaration_id, result = compare(candidates.get(head["declaration_no"], []), rows)
    content = snapshot(connection, declaration_id) if declaration_id else None
    source_sha = digest(content) if content else ""
    active = customs_approval_dao.current(connection, head, declaration_id, source_sha) if content else None
    return _approval_view(head, status, declaration_id, result, content, source_sha, active)


def approval_views(connection, heads, lines, *, refs=None, history=None):
    """列表共用一批当前来源；提交仍在写锁内重新读取、比对并验证版本。"""
    candidates = (
        declarations_by_number(connection, [head["declaration_no"] for head in heads])
        if refs is None
        else declarations_from_refs(connection, refs)
    )
    compared = {
        head["id"]: compare(candidates.get(head["declaration_no"], []), lines[head["id"]]) for head in heads
    }
    contents = snapshots_for_digest(connection, [identity for _, identity, _ in compared.values() if identity])
    if history is None:
        history = customs_approval_dao.for_receipts(
            connection, [head["id"] for head in heads if compared[head["id"]][1] in contents]
        )
    approved = {approval_version(row): row for row in history}
    result = {}
    for head in heads:
        status, identity, comparison = compared[head["id"]]
        content = contents.get(identity)
        sha = digest(content) if content else ""
        active = (
            approved.get((head["id"], head["revision"], head["content_sha256"], identity, sha))
            if content
            else None
        )
        result[head["id"]] = _approval_view(head, status, identity, comparison, content, sha, active)
    return result


def approval_version(row):
    return (
        row["receipt_id"],
        row["receipt_revision"],
        row["receipt_sha256"],
        row["customs_declaration_id"],
        row["source_sha256"],
    )


def _approval_view(head, status, declaration_id, result, content, source_sha, active):
    token = hashlib.sha256(
        f"{head['id']}:{head['revision']}:{head['content_sha256']}:{declaration_id}:{source_sha}:{status}".encode()
    ).hexdigest()
    stable = bool(content and content["declaration"]["content_sha256"] == source_sha)
    allowed = bool(stable and not active)
    auto_ok, manual_reason = auto_review(status, result)
    reason = manual_reason if allowed and not auto_ok else ""
    if active:
        reason = "当前版本已审核通过"
    elif not content:
        reason = "须先唯一匹配到 NS 报关单"
    elif not stable:
        reason = "NS 来源摘要尚未就绪，请重新同步后核对"
    view = CustomsApproval(
        token=token,
        approved=bool(active),
        allowed=allowed,
        # 一对一按行比价：拆行、合并、总价差异或未能比对均不能自动审核
        autoAllowed=allowed and auto_ok,
        label=("自动审核通过" if active["method"] == "auto" else "人工审核通过") if active else "待审核",
        reason=reason,
        approvedBy=active["approved_by"] if active else "",
        approvedAt=active["approved_at"].replace(tzinfo=UTC).isoformat() if active else "",
        note=(active["note"] or "") if active else "",
    )
    return view, declaration_id, source_sha, status, result


def logistics_approval_view(connection, head, rows, origin, logistics_reader):
    """电商（物流来源）审核视图：比对物流快照与回执明细，摘要取物流来源 content_sha256。

    与 NS 审核共用 customs_approvals 表，customs_declaration_id 存物流来源主键，source_sha256 存物流摘要。
    """
    source_id = origin.get("sourceId")
    source = (logistics_reader(connection, [source_id]) if logistics_reader and source_id else {}).get(
        source_id
    )
    source_sha = (source or {}).get("contentSha256") or ""
    active = customs_approval_dao.current(connection, head, source_id, source_sha) if source else None
    return _logistics_view(head, rows, source_id, source, active)


def logistics_approval_views(heads, lines, origins, sources, history):
    approved = {approval_version(row): row for row in history}
    result = {}
    for head in heads:
        source_id = origins[head["declaration_no"]]["sourceId"]
        source = sources.get(source_id)
        sha = (source or {}).get("contentSha256") or ""
        active = (
            approved.get((head["id"], head["revision"], head["content_sha256"], source_id, sha))
            if source
            else None
        )
        view = _logistics_view(head, lines[head["id"]], source_id, source, active)[0]
        result[head["id"]] = (view, source, active)
    return result


def _logistics_view(head, rows, source_id, source, active):
    status, _, result = compare_logistics([source] if source else [], rows)
    source_sha = (source or {}).get("contentSha256") or ""
    token = hashlib.sha256(
        f"{head['id']}:{head['revision']}:{head['content_sha256']}:{source_id}:{source_sha}:{status}".encode()
    ).hexdigest()
    stable = bool(source and source.get("contentSha256") == source_sha)
    allowed = bool(stable and not active)
    auto_ok, manual_reason = auto_review(status, result)
    reason = manual_reason if allowed and not auto_ok else ""
    if active:
        reason = "当前版本已审核通过"
    elif not source:
        reason = "须先唯一匹配到电商物流来源"
    elif not stable:
        reason = "电商来源摘要尚未就绪，请重新同步后核对"
    view = CustomsApproval(
        token=token,
        approved=bool(active),
        allowed=allowed,
        autoAllowed=allowed and auto_ok,
        label=("自动审核通过" if active["method"] == "auto" else "人工审核通过") if active else "待审核",
        reason=reason,
        approvedBy=active["approved_by"] if active else "",
        approvedAt=active["approved_at"].replace(tzinfo=UTC).isoformat() if active else "",
        note=(active["note"] or "") if active else "",
    )
    return view, source_id, source_sha, status, result


class CustomsApprovalService:
    def __init__(self, engine, events, *, origin_reader=None, logistics_reader=None):
        self.engine, self.events = engine, events
        self.origin_reader = origin_reader or customs_origins_by_number
        self.logistics_reader = logistics_reader

    def approve_batch(self, body, owner, *, business_line=None):
        if owner.startswith("service:"):
            raise ApiError(403, "服务身份只读，不能进行海关审核")
        if self.engine is None:
            raise ApiError(503, "业务数据库未配置")
        if business_line:
            # 先核实整批，避免混入越权项时已经通过前几张。
            with self.engine.connect() as connection:
                heads = customs_receipt_dao.ids(connection, [item.id for item in body.items])
                origins = self.origin_reader(connection, [row["declaration_no"] for row in heads])
                if len(heads) != len(body.items) or any(
                    receipt_origin(row["title_name"], origins[row["declaration_no"]])["businessLine"]
                    != business_line
                    for row in heads
                ):
                    raise ApiError(403, "所选回执不存在或不属于当前业务端")
        approved, skipped = [], []
        for item in body.items:
            try:
                number = self._commit(item, body, owner, business_line)
                approved.append(CustomsApproveOutcome(id=item.id, declarationNo=number))
            except ApiError as error:
                if error.status not in (404, 409, 422):
                    raise
                skipped.append(CustomsApproveOutcome(id=item.id, reason=error.message))
        return CustomsApproveResult(approved=approved, skipped=skipped)

    def _commit(self, item, body, owner, business_line=None):
        try:
            # 来源同步、财务审核和海关审核共用账本锁；与导入/换版串行。
            with write_lock.transaction(self.engine) as connection:
                head = customs_receipt_dao.head(connection, item.id, lock=True)
                if not head:
                    raise ApiError(404, "海关回执不存在")
                rows = customs_receipt_dao.current_lines(connection, [head["id"]])[head["id"]]
                number = head["declaration_no"]
                origin = receipt_origin(head["title_name"], self.origin_reader(connection, [number])[number])
                if business_line and origin["businessLine"] != business_line:
                    raise ApiError(403, "回执业务归属已变化，请重新查询")
                if origin["sourceSystem"] == "logistics":
                    return self._commit_logistics(connection, item, body, owner, head, rows, origin)
                view, declaration_id, source_sha, status, result = approval_view(connection, head, rows)
                origin_reason = approval_origin_reason(origin, declaration_id)
                if origin_reason:
                    raise ApiError(409, origin_reason)
                result = {**result, **origin}
                if view.token != item.token:
                    raise ApiError(409, "回执或 NS 来源已变化，请刷新后重新核对")
                if not view.approved:
                    if not view.allowed:
                        raise ApiError(409, view.reason)
                    if body.method == "auto" and not view.autoAllowed:
                        raise ApiError(409, f"{AUTO_RULE}：{view.reason}" if view.reason else AUTO_RULE)
                    # 说明选填；审核人、方式与时间写入不可变审核记录，作为操作审计
                    now = datetime.now(UTC).replace(tzinfo=None)
                    customs_approval_dao.approve(
                        connection,
                        {
                            "receipt_id": head["id"],
                            "receipt_revision": head["revision"],
                            "receipt_sha256": head["content_sha256"],
                            "customs_declaration_id": declaration_id,
                            "source_sha256": source_sha,
                            "method": body.method,
                            "approved_by": owner,
                            "note": body.note.strip() or None,
                        },
                        now,
                    )
                    customs_receipt_dao.update_head(
                        connection,
                        head["id"],
                        {
                            "ns_declaration_id": declaration_id,
                            "match_status": status,
                            "match_result": result,
                            "matched_at": now,
                        },
                        now,
                    )
                release_if_ready(connection, declaration_id, self.events)
                return head["declaration_no"]
        except SQLAlchemyError:
            raise ApiError(503, "海关审核结果暂无法确认，部分单据可能已通过，请刷新核实后再操作") from None

    def _commit_logistics(self, connection, item, body, owner, head, rows, origin):
        """电商海关审核通过后准备子采购单，待财务审核后放行。"""
        view, source_id, source_sha, status, result = logistics_approval_view(
            connection, head, rows, origin, self.logistics_reader
        )
        if view.token != item.token:
            raise ApiError(409, "回执或电商来源已变化，请刷新后重新核对")
        issues = logistics_invoicing_issues_by_ids(connection, [source_id]).get(source_id, [])
        if issues:
            raise ApiError(409, f"物流开票来源缺少必要数据：{'；'.join(issues[:3])}，请同步补齐后重新核对")
        if not view.approved:
            if not view.allowed:
                raise ApiError(409, view.reason)
            if body.method == "auto" and not view.autoAllowed:
                raise ApiError(409, f"{AUTO_RULE}：{view.reason}" if view.reason else AUTO_RULE)
            now = datetime.now(UTC).replace(tzinfo=None)
            approval_id = customs_approval_dao.approve(
                connection,
                {
                    "receipt_id": head["id"],
                    "receipt_revision": head["revision"],
                    "receipt_sha256": head["content_sha256"],
                    "customs_declaration_id": source_id,
                    "source_sha256": source_sha,
                    "method": body.method,
                    "approved_by": owner,
                    "note": body.note.strip() or None,
                },
                now,
            )
            # 电商不写 ns_declaration_id，只更新比对结论与来源归属。
            customs_receipt_dao.update_head(
                connection,
                head["id"],
                {
                    "match_status": status,
                    "match_result": {**result, **origin},
                    "matched_at": now,
                },
                now,
            )
        else:
            approval_id = customs_approval_dao.current(connection, head, source_id, source_sha)["id"]
            source = logistics_basis_versions(connection, [source_id]).get(source_id, {})
            if reason := ecommerce_invoicing_reason(source.get("customs_title")):
                raise ApiError(409, reason)
        publish_ecommerce(connection, self.events, head, rows, source_id, approval_id, owner)
        return head["declaration_no"]


def publish_ecommerce(connection, events, head, rows, source_id, approval_id, owner):
    """海关生成采购，财务沿同一链路锁定并复核本次采购范围。"""
    events.publish(
        connection,
        EcommerceApproved(
            receipt_id=head["id"],
            declaration_no=head["declaration_no"],
            logistics_declaration_id=source_id,
            approval_id=approval_id,
            approved_by=owner,
            lines=tuple(
                EcommerceReceiptLine(
                    item_no=row["item_no"],
                    name=row["name"],
                    specification=row.get("specification"),
                    deal_quantity=row.get("deal_quantity"),
                    deal_unit=row["deal_unit"],
                    currency=row.get("currency"),
                )
                for row in rows
            ),
        ),
    )
