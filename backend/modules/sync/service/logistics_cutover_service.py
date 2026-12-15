"""同路径接口换代的人工审核门槛：保存依据，不迁移来源 ID 或修改票据关联。"""

from datetime import UTC, datetime

from backend.core.errors import ApiError
from backend.core.write_lock import transaction
from backend.integrations.logistics.contract import FINAL_PROTOCOL
from backend.modules.source.public import logistics_legacy_state

from ..dao import logistics_job_dao as jobs
from ..dao import logistics_plan_dao as plans
from ..policy.logistics_policy import DEFAULT_TIME


class LogisticsCutoverService:
    def __init__(self, engine, scope, require_admin):
        self.engine, self.scope, self.require_admin = engine, scope, require_admin

    def state(self, connection):
        legacy = logistics_legacy_state(connection, self.scope)
        plan = plans.get(connection, self.scope)
        confirmation = plan["mapping_confirmation"] if plan else None
        confirmed = not legacy["count"] or bool(
            confirmation
            and confirmation.get("protocol") == FINAL_PROTOCOL
            and confirmation.get("legacyDigest") == legacy["digest"]
        )
        return {
            "required": legacy["count"] > 0,
            "confirmed": confirmed,
            "legacyCount": legacy["count"],
            "legacyDigest": legacy["digest"],
            "confirmation": confirmation,
            "reason": "旧来源人工核对尚未确认，仅允许按柜验证；不能把未转换的旧资料判为撤销或新的开票来源"
            if not confirmed
            else "可开始新版当前资料完整检查，逐份来源的待复核状态仍保留",
        }

    def ensure_full(self, connection, container_no):
        if not container_no:
            state = self.state(connection)
            if not state["confirmed"]:
                raise ApiError(409, state["reason"])

    def confirm(self, owner, body):
        self.require_admin(owner)
        now = datetime.now(UTC).replace(tzinfo=None)
        with transaction(self.engine) as connection:
            if jobs.active(connection, self.scope):
                raise ApiError(409, "请先等待活动轮次结束，再确认旧来源核对依据")
            state = self.state(connection)
            if not state["required"]:
                raise ApiError(409, "当前环境没有旧回传来源，无需切换核对确认")
            if body.legacyDigest != state["legacyDigest"]:
                raise ApiError(409, "旧来源核对范围已变化，请刷新并重新审核")
            receipt = state["confirmation"]
            if (
                receipt
                and receipt.get("requestId") == body.requestId
                and receipt.get("reference") != body.reference
            ):
                raise ApiError(409, "同一核对请求编号不能修改审核依据")
            if state["confirmed"]:
                return state
            previous = plans.get(connection, self.scope, lock=True)
            values = {
                "owner": owner,
                "protocol": FINAL_PROTOCOL,
                "revision": previous["revision"] + 1 if previous else 1,
                "enabled": False,
                "times": previous["times"] if previous else [DEFAULT_TIME],
                "next_run_at": None,
                "pause_reason": "已确认旧来源人工核对依据，定时计划仍需手动保存启用",
                "updated_at": now,
                "mapping_confirmation": {
                    "history": [
                        *receipt.get("history", []),
                        {key: value for key, value in receipt.items() if key != "history"},
                    ]
                    if receipt
                    else [],
                    "requestId": body.requestId,
                    "protocol": FINAL_PROTOCOL,
                    "legacyDigest": state["legacyDigest"],
                    "legacyCount": state["legacyCount"],
                    "reviewedBy": owner,
                    "reviewedAt": now.isoformat() + "Z",
                    "reference": body.reference,
                },
            }
            plans.save(connection, self.scope, previous, values)
            return self.state(connection)
