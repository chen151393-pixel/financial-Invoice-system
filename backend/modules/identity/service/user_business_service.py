"""岗位来自飞书部门，只维护统一负责业务，不改变登录角色与权限。"""

from datetime import UTC, datetime

from sqlalchemy.exc import SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.write_lock import transaction

from ..dao import audit_dao, department_dao, user_dao
from ..policy.directory_display_policy import covered_departments
from ..policy.user_business_policy import business_profile
from ..vo.user_business_vo import UserBusinessDetail


def business_detail(connection, user):
    _, groups = covered_departments(department_dao.all_departments(connection))
    departments = user_dao.departments_by_user(connection, [user["id"]]).get(user["id"], set())
    profile = business_profile(user, departments, groups)
    duties = {}
    for code, label in (("purchase", "采购"), ("finance", "财务")):
        allowed = profile["allowed"] and profile["dutyType"] == code
        duties[code] = {
            "lines": profile["businessLines"] if profile["dutyType"] == code else [],
            "allowed": allowed,
            "reason": f"可维护{label}负责业务" if allowed else f"当前不属于在职{label}部门成员，既有分工保留",
        }
    return UserBusinessDetail(
        userId=user["id"], name=user["name"], revision=user["business_revision"], **profile, **duties
    )


def apply_business(connection, user, body, actor, now, *, allow_unchanged=False):
    """调用方持有人员锁和同一事务，统一保存与兼容独立接口共用校验、版本和审计。"""
    current = business_detail(connection, user)
    if body.revision != current.revision:
        raise ApiError(409, "人员业务分工已变化，请重新读取后保存")
    if body.businessLines is None:
        legacy_type = "purchase" if body.purchase else "finance" if body.finance else None
        if legacy_type and legacy_type != current.dutyType:
            raise ApiError(400, "岗位类型由飞书部门决定，不能设置另一岗位的负责业务")
        lines = body.purchase or body.finance or []
    else:
        lines = body.businessLines
    after = sorted(lines)
    # 未匹配岗位、离职或部门冲突也可调整访问权限，但不能借此修改负责业务。
    if allow_unchanged and after == sorted(current.businessLines):
        return
    if not current.allowed:
        raise ApiError(400, current.reason)
    if not user_dao.set_business_lines(connection, user["id"], after, body.revision, now):
        raise ApiError(409, "人员业务分工已变化，请重新读取后保存")
    audit_dao.add(
        connection,
        actor,
        "user_business",
        str(user["id"]),
        {"dutyType": current.dutyType, "before": current.businessLines, "after": after},
        now,
    )


class UserBusinessService:
    def __init__(self, engine, identity):
        self.engine, self.identity = engine, identity

    def detail(self, user_id, actor):
        self.identity.require_manage(actor)
        try:
            with self.engine.connect() as connection:
                user = user_dao.get(connection, user_id)
                if user is None:
                    raise ApiError(404, "人员不存在，请先同步飞书成员")
                return business_detail(connection, user)
        except SQLAlchemyError:
            raise ApiError(503, "人员业务分工读取失败，请刷新后重试") from None

    def save(self, user_id, body, actor):
        self.identity.require_manage(actor)
        try:
            with transaction(self.engine, "identity") as connection:
                self.identity.require_manage(actor)
                user = user_dao.get(connection, user_id, lock=True)
                if user is None:
                    raise ApiError(404, "人员不存在，请先同步飞书成员")
                now = datetime.now(UTC).replace(tzinfo=None)
                apply_business(connection, user, body, actor, now)
                return business_detail(connection, user_dao.get(connection, user_id))
        except SQLAlchemyError:
            raise ApiError(503, "人员业务分工保存结果待核实，请重新读取，勿直接重复提交") from None
