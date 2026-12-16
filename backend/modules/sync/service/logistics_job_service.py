"""持久物流作业：事务外读取一页，完整轮次在同一事务保存来源及对账。"""

import hashlib
from collections import defaultdict
from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.write_lock import transaction
from backend.integrations.logistics.contract import FINAL_PROTOCOL
from backend.modules.source.public import logistics_invoicing_issues, logistics_run_counts

from ..dao import logistics_job_dao as dao
from ..dto.logistics_response_dto import LogisticsPage
from ..policy.logistics_policy import job_view
from ..public import LogisticsDeclarationsFetched, LogisticsSnapshotCompleted
from ..vo.logistics_issue_vo import invoicing_issue_view
from .logistics_cutover_service import LogisticsCutoverService


def now_utc():
    return datetime.now(UTC).replace(tzinfo=None)


def cursor_digest(cursor):
    # 区分首页无游标与上游字符串游标，原文绝不改写。
    return hashlib.sha256(("first" if cursor is None else "cursor:" + cursor).encode()).hexdigest()


def logistics_scope(base_url):
    """应用和运维重建共用同一已规范化基础域名身份，不请求上游。"""
    return hashlib.sha256(base_url.encode()).hexdigest()


class LogisticsJobService:
    def __init__(self, engine, client, events, require_admin):
        self.engine, self.client, self.events, self.require_admin = engine, client, events, require_admin
        self.scope = logistics_scope(client.base_url)
        self.cutover = LogisticsCutoverService(engine, self.scope, require_admin)

    def blocker(self):
        if self.engine is None:
            return "尚未配置业务数据库"
        return self.client.blocker()

    def enqueue(
        self,
        connection,
        owner,
        request_id,
        container_no,
        limit,
        trigger="manual",
        start_date=None,
        end_date=None,
    ):
        previous = dao.get(connection, self.scope, request_id, lock=True)
        if previous:
            if previous["protocol"] != FINAL_PROTOCOL:
                raise ApiError(409, "该请求属于旧接口轮次，暂存记录已保留；请使用新请求编号从首页重新拉取")
            if (
                previous["container_no"] != container_no
                or previous["page_limit"] != limit
                or previous["start_date"] != start_date
                or previous["end_date"] != end_date
            ):
                raise ApiError(409, "同一请求编号不能更换柜号、实际装柜日期或分页大小")
            return previous
        if dao.active(connection, self.scope):
            raise ApiError(409, "物流已有活动拉取，请等待该轮结束")
        self.cutover.ensure_full(connection, container_no)
        dao.create(
            connection,
            {
                "scope_key": self.scope,
                "protocol": FINAL_PROTOCOL,
                "request_id": request_id,
                "owner": owner,
                "container_no": container_no,
                "start_date": start_date,
                "end_date": end_date,
                "page_limit": limit,
                "trigger_type": trigger,
                "phase": "queued",
                "page_count": 0,
                "read_count": 0,
            },
        )
        return dao.get(connection, self.scope, request_id)

    def start(self, owner, body):
        self.require_admin(owner)
        if reason := self.blocker():
            raise ApiError(409, reason)
        with transaction(self.engine) as connection:
            row = self.enqueue(
                connection,
                owner,
                body.requestId,
                body.containerNo,
                body.limit,
                start_date=body.startDate,
                end_date=body.endDate,
            )
        return job_view(row)

    def list(self, owner, page, size):
        self.require_admin(owner)
        if self.engine is None:
            raise ApiError(503, "尚未配置业务数据库")
        with self.engine.connect() as connection:
            rows, total = dao.listing(connection, self.scope, page, size)
        return {
            "items": [job_view(row) for row in rows],
            "total": total,
            "page": page,
            "pageSize": size,
            "pages": max(1, (total + size - 1) // size),
        }

    def read(self, owner, request_id):
        self.require_admin(owner)
        if self.engine is None:
            raise ApiError(503, "尚未配置业务数据库")
        with self.engine.connect() as connection:
            row = dao.get(connection, self.scope, request_id)
            if not row:
                raise ApiError(404, "物流作业不存在")
            view = job_view(row)
            result = view["result"] or {}
            if issues := result.get("invoicingIssues"):
                by_page = defaultdict(list)
                for index, issue in enumerate(issues):
                    by_page[issue["pageNo"] - 1].append(index)
                details = {}
                for page_no, payload in dao.selected_payloads(connection, row["id"], list(by_page)):
                    for index in by_page[page_no]:
                        details[index] = invoicing_issue_view(issues[index], payload["data"])
                view["result"] = {
                    **result,
                    "invoicingIssues": [
                        details[index] if index in details else invoicing_issue_view(issue)
                        for index, issue in enumerate(issues)
                    ],
                }
            return view

    def _validated_page(self, row):
        try:
            payload = LogisticsPage.model_validate(
                self.client.page(
                    row["container_no"], row["page_limit"], row["cursor"], row["start_date"], row["end_date"]
                )
            ).model_dump()
        except ValidationError:
            raise ApiError(
                502, "物流响应不符合两表最终版本契约（字段、身份、版本、时间或数值格式），本轮未保存"
            ) from None
        paging = payload["page"]
        if len(payload["data"]) > row["page_limit"]:
            raise ApiError(502, "物流返回份数超过本页 limit，可能仍在运行旧接口；本轮未保存")
        if paging["hasMore"] and (not paging["nextCursor"] or len(paging["nextCursor"]) > 4096):
            raise ApiError(502, "物流接口缺少有效下一页游标，本轮未保存")
        if not paging["hasMore"] and paging["nextCursor"] is not None:
            raise ApiError(502, "物流接口结束标记与游标矛盾，本轮未保存")
        if row["container_no"] and any(
            record["containerNo"] != row["container_no"] for record in payload["data"]
        ):
            raise ApiError(502, "物流接口返回了查询柜号之外的资料，本轮未保存")
        if row["start_date"] and any(
            not record.get("actualLoadingDate")
            or not row["start_date"] <= record["actualLoadingDate"] <= row["end_date"]
            for record in payload["data"]
        ):
            raise ApiError(502, "物流接口返回了实际装柜日期范围之外的资料，本轮未保存")
        return payload

    def step(self):
        with self.engine.connect() as connection:
            row = dao.active(connection, self.scope)
        if not row:
            return False
        if row["protocol"] != FINAL_PROTOCOL:
            self._fail(row, "旧接口轮次禁止在新版继续；暂存与历史保留，请从首页重新拉取")
            return True
        try:
            self.require_admin(row["owner"])
            with transaction(self.engine) as connection:
                current = dao.get(connection, self.scope, row["request_id"], lock=True)
                if current["protocol"] != FINAL_PROTOCOL or current["phase"] not in ("queued", "running"):
                    return True
                dao.change(connection, row["id"], {"phase": "running", "updated_at": now_utc()})
            payload = self._validated_page(row)
            # 后台读取期间角色可能被撤销，提交前再次核对实际管理员身份。
            self.require_admin(row["owner"])
            with transaction(self.engine) as connection:
                current = dao.get(connection, self.scope, row["request_id"], lock=True)
                if (
                    current["protocol"] != FINAL_PROTOCOL
                    or current["phase"] != "running"
                    or current["page_count"] != row["page_count"]
                ):
                    return True
                next_cursor = payload["page"]["nextCursor"]
                if payload["page"]["hasMore"] and (
                    next_cursor == row["cursor"]
                    or dao.cursor_seen(connection, row["id"], cursor_digest(next_cursor))
                ):
                    raise ApiError(502, "物流分页游标重复或未推进，本轮未保存")
                dao.save_page(
                    connection,
                    {
                        "job_id": row["id"],
                        "page_no": row["page_count"],
                        "cursor_sha256": cursor_digest(row["cursor"]),
                        "payload": payload,
                    },
                )
                values = {
                    "cursor": next_cursor,
                    "page_count": row["page_count"] + 1,
                    "read_count": row["read_count"] + len(payload["data"]),
                    "updated_at": now_utc(),
                }
                if not payload["page"]["hasMore"]:
                    self.cutover.ensure_full(connection, row["container_no"])
                    invoicing_failed = 0
                    invoicing_issues = []
                    for page_no, page in enumerate(dao.payloads(connection, row["id"]), 1):
                        for record in page["data"]:
                            issues = logistics_invoicing_issues(record)
                            if issues:
                                invoicing_failed += 1
                                if len(invoicing_issues) < 100:
                                    invoicing_issues.append(
                                        {
                                            "declarationId": record["declarationId"],
                                            "containerNo": record["containerNo"],
                                            "pageNo": page_no,
                                            "declarationNo": record["declarationNo"],
                                            "customsTitle": record["customsTitle"],
                                            "fields": issues[:30],
                                            "omittedFields": max(0, len(issues) - 30),
                                        }
                                    )
                        self.events.publish(
                            connection,
                            LogisticsDeclarationsFetched(self.scope, row["id"], tuple(page["data"])),
                        )
                    self.events.publish(
                        connection,
                        LogisticsSnapshotCompleted(
                            self.scope,
                            row["id"],
                            row["container_no"],
                            start_date=row["start_date"],
                            end_date=row["end_date"],
                        ),
                    )
                    result = logistics_run_counts(connection, row["id"])
                    if invoicing_failed:
                        result = {
                            **result,
                            "invoicingFailed": invoicing_failed,
                            "invoicingIssues": invoicing_issues,
                            "omittedDeclarations": invoicing_failed - len(invoicing_issues),
                        }
                    values.update(phase="completed", result=result, finished_at=now_utc())
                dao.change(connection, row["id"], values)
        except ApiError as error:
            self._fail(row, error.message)
        except SQLAlchemyError:
            # 若提交应答丢失，重新读取完成状态；不能把已提交的有效轮次覆写为失败。
            self._fail(row, "业务库保存异常；请查看本轮状态后重新拉取")
        return True

    def _fail(self, row, message):
        with transaction(self.engine) as connection:
            current = dao.get(connection, self.scope, row["request_id"], lock=True)
            if current["phase"] in ("queued", "running") and current["page_count"] == row["page_count"]:
                dao.change(
                    connection,
                    row["id"],
                    {
                        "phase": "failed",
                        "error": message[:500],
                        "finished_at": now_utc(),
                        "updated_at": now_utc(),
                    },
                )
