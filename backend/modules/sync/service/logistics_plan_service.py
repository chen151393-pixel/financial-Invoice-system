"""物流每日全量检查：复用北京时间调度与同一个作业队列。"""

from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from backend.core.errors import ApiError
from backend.core.write_lock import transaction
from backend.integrations.logistics.contract import FINAL_PROTOCOL

from ..dao import logistics_job_dao as jobs
from ..dao import logistics_plan_dao as plans
from ..policy.logistics_policy import DEFAULT_TIME
from ..policy.schedule_policy import local_today, next_time
from .logistics_job_service import now_utc


class LogisticsPlanService:
    def __init__(self, jobs):
        self.jobs, self.engine, self.scope = jobs, jobs.engine, jobs.scope

    def configuration(self, owner):
        self.jobs.require_admin(owner)
        reason = self.jobs.blocker()
        row = None
        cutover = None
        if self.engine is not None:
            with self.engine.connect() as connection:
                row = plans.get(connection, self.scope)
                cutover = self.jobs.cutover.state(connection)
        plan = {
            "revision": row["revision"] if row else 0,
            "enabled": bool(row and row["protocol"] == FINAL_PROTOCOL and row["enabled"]),
            "times": row["times"] if row else [DEFAULT_TIME],
            "lookbackDays": row["lookback_days"] if row else None,
            "nextRunAt": row["next_run_at"].isoformat() + "Z" if row and row["next_run_at"] else None,
            "pauseReason": row["pause_reason"] if row else None,
            "protocol": row["protocol"] if row else FINAL_PROTOCOL,
        }
        return {
            "plan": plan,
            "pull": {
                "allowed": reason is None,
                "reason": reason or "可按货柜号和实际装柜日期拉取当前有效 BR 报关最终版",
            },
            "save": {"allowed": self.engine is not None, "reason": "启用计划前需配置物流域名与独立密钥"},
            "cutover": cutover,
            "protocol": FINAL_PROTOCOL,
            "connectionLabel": "配置已就绪，待实际查询验证" if not reason else "配置未就绪",
            "timezone": "Asia/Shanghai",
        }

    def save(self, owner, body):
        self.jobs.require_admin(owner)
        if self.engine is None:
            raise ApiError(503, "尚未配置业务数据库")
        if body.enabled and (reason := self.jobs.blocker()):
            raise ApiError(409, reason)
        with transaction(self.engine) as connection:
            if body.enabled:
                self.jobs.cutover.ensure_full(connection, "")
            row = plans.get(connection, self.scope, lock=True)
            if body.revision != (row["revision"] if row else 0):
                raise ApiError(409, "计划已修改，请刷新后重新编辑")
            plans.save(
                connection,
                self.scope,
                row,
                {
                    "owner": owner,
                    "protocol": FINAL_PROTOCOL,
                    "pause_reason": None,
                    "enabled": body.enabled,
                    "revision": body.revision + 1,
                    "times": body.times,
                    "lookback_days": body.lookbackDays,
                    "next_run_at": next_time(body.times, now_utc()) if body.enabled else None,
                    "updated_at": now_utc(),
                },
            )
        return self.configuration(owner)

    def tick(self, now=None):
        now = now or now_utc()
        with self.engine.connect() as connection:
            row = plans.get(connection, self.scope)
        if not row or row["protocol"] != FINAL_PROTOCOL or not row["enabled"] or row["next_run_at"] > now:
            return
        try:
            self.jobs.require_admin(row["owner"])
        except ApiError:
            with transaction(self.engine) as connection:
                current = plans.get(connection, self.scope, lock=True)
                if current and current["revision"] == row["revision"]:
                    plans.save(
                        connection,
                        self.scope,
                        current,
                        {
                            "enabled": False,
                            "pause_reason": "计划保存人已失去管理员权限，计划已停用",
                            "next_run_at": None,
                            "revision": current["revision"] + 1,
                            "updated_at": now,
                        },
                    )
            return
        if self.jobs.blocker():
            return
        with transaction(self.engine) as connection:
            current = plans.get(connection, self.scope, lock=True)
            if (
                not current
                or current["protocol"] != FINAL_PROTOCOL
                or not current["enabled"]
                or current["next_run_at"] > now
                or jobs.active(connection, self.scope)
            ):
                return
            state = self.jobs.cutover.state(connection)
            if not state["confirmed"]:
                plans.save(
                    connection,
                    self.scope,
                    current,
                    {
                        "enabled": False,
                        "next_run_at": None,
                        "pause_reason": state["reason"],
                        "revision": current["revision"] + 1,
                        "updated_at": now,
                    },
                )
                return
            request_id = str(
                uuid5(
                    NAMESPACE_URL,
                    f"logistics:{self.scope}:{current['revision']}:{current['next_run_at'].isoformat()}",
                )
            )
            today = local_today(now)
            start_date = (
                (today - timedelta(days=current["lookback_days"] - 1)).isoformat()
                if current["lookback_days"]
                else None
            )
            self.jobs.enqueue(
                connection,
                current["owner"],
                request_id,
                "",
                20,
                "schedule",
                start_date=start_date,
                end_date=today.isoformat() if start_date else None,
            )
            plans.save(
                connection,
                self.scope,
                current,
                {"next_run_at": next_time(current["times"], now), "updated_at": now},
            )
