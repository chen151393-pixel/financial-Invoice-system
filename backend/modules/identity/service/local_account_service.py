"""管理独立密码身份。密码派生放在事务外，写入前复核管理员和凭证版本。"""

import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.core.errors import ApiError
from backend.core.write_lock import transaction

from ..dao import audit_dao, user_dao
from ..dao import local_account_dao as accounts
from ..policy import password_policy
from ..policy.login_policy import login_denial, member_actor
from ..policy.role_policy import ROLES
from ..vo.local_account_vo import TemporaryCredential


def now_utc():
    return datetime.now(UTC).replace(tzinfo=None)


def temporary(pk, username, password, expires):
    return TemporaryCredential(
        id=pk, username=username, temporaryPassword=password, expiresAt=expires.isoformat() + "Z"
    )


class LocalAccountService:
    def __init__(self, engine, identity):
        self.engine, self.identity = engine, identity

    def available(self):
        if self.engine is None:
            return False
        try:
            with self.engine.connect() as connection:
                return accounts.available(connection)
        except SQLAlchemyError:
            # 数据库暂不可用时，保留原应急入口。
            return False

    def _admin(self, actor):
        self.identity.require_admin(actor, message="仅系统管理员可以创建账号和重置密码")

    def create(self, body, actor):
        self._admin(actor)
        username = body.username.lower()
        if username == self.identity.settings.admin_user.casefold():
            raise ApiError(409, "该用户名为应急管理员保留")
        if body.role not in ROLES:
            raise ApiError(400, "请选择有效角色")
        if len(set(body.accessLines)) != len(body.accessLines):
            raise ApiError(400, "业务范围不能重复")
        lines = sorted(body.accessLines)
        password = secrets.token_urlsafe(18)
        digest = password_policy.digest(password)
        now = now_utc()
        expires = now + timedelta(hours=24)
        try:
            with transaction(self.engine, "identity") as connection:
                self._admin(actor)
                pk = accounts.create(
                    connection, "local:" + uuid4().hex, username, body.name, lines, digest, expires, now
                )
                user_dao.replace_roles(connection, pk, [body.role], True, actor, now)
                audit_dao.add(
                    connection,
                    actor,
                    "local_create",
                    str(pk),
                    {"username": username, "roles": [body.role], "accessLines": lines},
                    now,
                )
        except IntegrityError:
            raise ApiError(409, "用户名已使用，已删除账号的名称也不能重复使用") from None
        except SQLAlchemyError:
            raise ApiError(503, "创建结果待核实，请刷新账号列表，必要时重置密码") from None
        return temporary(pk, username, password, expires)

    def reset(self, pk, revision, actor):
        self._admin(actor)
        password = secrets.token_urlsafe(18)
        digest = password_policy.digest(password)
        now = now_utc()
        expires = now + timedelta(hours=24)
        try:
            with transaction(self.engine, "identity") as connection:
                self._admin(actor)
                user = user_dao.get(connection, pk, lock=True)
                if not user or not user["local_username"]:
                    raise ApiError(404, "本地账号不存在")
                if member_actor(user) == actor:
                    raise ApiError(403, "请在登录页使用当前密码修改自己的密码")
                if user["credential_revision"] != revision:
                    raise ApiError(409, "密码状态已变化，请刷新列表再确认")
                accounts.change_password(connection, pk, digest, expires, now)
                audit_dao.add(connection, actor, "local_reset", str(pk), {"revision": revision + 1}, now)
        except SQLAlchemyError:
            raise ApiError(503, "密码重置结果待核实，请刷新列表") from None
        self.identity.revoke_sessions(member_actor(user))
        return temporary(pk, user["local_username"], password, expires)

    def authenticate(self, username, password, new_password, confirmation):
        if self.engine is None:
            raise ApiError(401, "用户名或密码错误")
        try:
            with self.engine.connect() as connection:
                record = accounts.credentials(connection, username.lower())
            valid = password_policy.matches(password, record["password_digest"] if record else None)
            if not record or not valid:
                if record:
                    with self.engine.begin() as connection:
                        audit_dao.add(
                            connection,
                            "anonymous",
                            "login_failed",
                            str(record["id"]),
                            {"method": "local"},
                            now_utc(),
                        )
                raise ApiError(401, "用户名或密码错误")
            changing = new_password is not None
            if record["temporary_until"] is not None:
                if record["temporary_until"] <= now_utc():
                    raise ApiError(401, "临时密码已过期，请联系管理员重置")
                if not changing:
                    raise ApiError(400, "请勾选“首次登录或修改密码”，输入临时密码并设置新密码")
            digest = password_policy.replacement(password, new_password, confirmation) if changing else None
            with transaction(self.engine, "identity") as connection:
                now = now_utc()
                user = user_dao.get(connection, record["id"], lock=True)
                if (
                    not user
                    or user["credential_revision"] != record["credential_revision"]
                    or (user["temporary_until"] is not None and user["temporary_until"] <= now)
                ):
                    raise ApiError(401, "登录凭证已失效，请重新登录")
                user, roles = self.identity.access.principal(connection, record["user_id"])
                if login_denial(user, roles):
                    raise ApiError(403, "账号已停用或未分配角色，请联系管理员")
                actor = member_actor(user)
                revision = record["credential_revision"]
                if digest:
                    accounts.change_password(connection, user["id"], digest, None, now)
                    revision += 1
                    audit_dao.add(
                        connection, actor, "password_change", str(user["id"]), {"revision": revision}, now
                    )
                user_dao.touch_login(connection, user["id"], now)
                audit_dao.add(
                    connection, actor, "login", str(user["id"]), {"roles": roles, "method": "local"}, now
                )
        except SQLAlchemyError:
            raise ApiError(503, "账号登录暂不可用，请稍后重试") from None
        if changing:
            self.identity.revoke_sessions(actor)
        return actor, revision
