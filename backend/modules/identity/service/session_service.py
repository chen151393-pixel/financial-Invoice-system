"""会话与身份：应急管理员账号密码登录、飞书登录签发会话、每次请求的身份校验。

会话仍在 API 进程内存中（单进程部署约束不变）；飞书人员每次请求按数据库校验在职与角色，
停用或收回全部角色后下一次请求立即失效。
"""

import hashlib
import hmac
import secrets
import time
from threading import Lock

from backend.core.errors import ApiError

from ..policy.api_page_policy import required_pages
from ..policy.login_policy import feishu_user_id
from ..policy.page_policy import PAGE_CODES
from ..policy.role_policy import EMERGENCY_ROLES, ROLES, can_manage_access

SESSION_SECONDS = 8 * 3600


def same(left: str, right: str) -> bool:
    return hmac.compare_digest(
        hashlib.sha256(left.encode()).digest(), hashlib.sha256(right.encode()).digest()
    )


class IdentityService:
    def __init__(self, settings, access=None):
        self.settings = settings
        self.access = access
        self.sessions = {}
        self.attempts = {}
        self.lock = Lock()

    def check_origin(self, origin):
        if origin != self.settings.origin:
            raise ApiError(403, "请求来源不匹配")

    def _issue_session(self, session_token, now, actor):
        """调用方持有self.lock。"""
        self.sessions = {key: value for key, value in self.sessions.items() if value[1] > now}
        self.sessions.pop(session_token, None)
        if len(self.sessions) >= 1000:
            self.sessions.pop(next(iter(self.sessions)))
        token = secrets.token_hex(32)
        self.sessions[token] = (actor, now + SESSION_SECONDS)
        return token

    def issue(self, actor, session_token=None):
        """飞书登录校验通过后签发会话；调用方已完成全部资格校验。"""
        with self.lock:
            return self._issue_session(session_token, time.monotonic(), actor)

    def open_local_session(self, *, origin, ip, host, session_token=None):
        """旧客户端兼容入口；账号密码登录启用后不再签发免密会话。"""
        self.check_origin(origin)
        raise ApiError(403, "请使用账号和密码登录")

    def login(self, username, password, *, origin, ip, session_token=None):
        self.check_origin(origin)
        if not self.settings.admin_password_login:
            raise ApiError(403, "管理员账号密码登录已关闭，请使用飞书登录")
        if not self.settings.admin_password:
            raise ApiError(503, "请在服务器配置非空的 ADMIN_PASSWORD")
        now = time.monotonic()
        with self.lock:
            self.sessions = {key: value for key, value in self.sessions.items() if value[1] > now}
            self.attempts = {key: value for key, value in self.attempts.items() if value[1] > now}
            count, until = self.attempts.get(ip, (0, now + 900))
            if count >= 10:
                raise ApiError(429, "登录尝试过多，请稍后再试")
            if not (
                same(username, self.settings.admin_user) and same(password, self.settings.admin_password)
            ):
                if len(self.attempts) >= 1000 and ip not in self.attempts:
                    raise ApiError(429, "登录尝试过多，请稍后再试")
                self.attempts[ip] = (count + 1, until)
                raise ApiError(401, "用户名或密码错误")
            self.attempts.pop(ip, None)
            return self._issue_session(session_token, now, f"user:{self.settings.admin_user}")

    def owner(self, *, authorization="", session_token=None, method="GET", origin=None, principal=None):
        if (
            len(self.settings.service_key) >= 32
            and authorization.startswith("Bearer ")
            and same(authorization[7:], self.settings.service_key)
        ):
            if principal is not None:
                principal["description"] = self._describe("service:feishu", None, [])
            return "service:feishu"
        with self.lock:
            session = self.sessions.get(session_token)
        if not session or session[1] <= time.monotonic():
            raise ApiError(401, "请先登录")
        if method not in ("GET", "HEAD"):
            self.check_origin(origin)
        user_id = feishu_user_id(session[0])
        user, roles = None, []
        if user_id is not None:
            user, roles = self.access.current(user_id) if self.access is not None else (None, [])
            if not (user and user["active"] and user["enabled"] and roles):
                with self.lock:
                    self.sessions.pop(session_token, None)
                raise ApiError(401, "账号已停用或权限已收回，请重新登录")
        elif session[0] == f"user:{self.settings.admin_user}":
            roles = list(EMERGENCY_ROLES)
        if principal is not None:
            # 只复用当前 HTTP 请求内已校验的身份；下一请求仍重新读取停用、角色与页面授权。
            principal["description"] = self._describe(session[0], user, roles)
        return session[0]

    def roles_of(self, actor):
        """当前生效角色代码；服务身份没有角色。"""
        if actor == f"user:{self.settings.admin_user}":
            return list(EMERGENCY_ROLES)
        user_id = feishu_user_id(actor)
        if user_id is None or self.access is None:
            return []
        user, roles = self.access.current(user_id)
        return roles if user and user["active"] and user["enabled"] else []

    def describe(self, actor):
        """GET /api/session 的当前身份说明；只含展示所需字段。"""
        user_id = feishu_user_id(actor)
        if user_id is not None and self.access is not None:
            user, roles = self.access.current(user_id)
        elif actor == f"user:{self.settings.admin_user}":
            user, roles = None, list(EMERGENCY_ROLES)
        else:
            user, roles = None, []
        return self._describe(actor, user, roles)

    def _describe(self, actor, user, roles):
        user_id = feishu_user_id(actor)
        if user_id is not None and self.access is not None:
            name, kind = (user["name"] if user else user_id), "feishu"
        elif actor == f"user:{self.settings.admin_user}":
            name, kind = "管理员（应急账号）", "admin"
        else:
            name, kind = actor, "service"
        pages = self.pages_of(roles)
        return {
            "kind": kind,
            "name": name,
            "roles": [{"code": code, "label": ROLES[code]} for code in roles],
            "canManageAccess": "access" in pages,
            "pages": pages,
        }

    def pages_of(self, roles):
        if "admin" in roles:
            return list(PAGE_CODES)
        return self.access.pages(roles) if self.access is not None else []

    def require_api(self, actor, method, route, *, pages=None):
        required = required_pages(method, route)
        # 服务密钥沿用原有接口范围，仍不能绕过已有管理员业务校验。
        if required is None or actor == "service:feishu":
            return
        allowed = self.pages_of(self.roles_of(actor)) if pages is None else pages
        if not set(required).intersection(allowed):
            raise ApiError(403, "没有此页面的访问权限，请联系系统管理员")

    def require_manage(self, actor):
        roles = self.roles_of(actor)
        if "access" not in self.pages_of(roles):
            raise ApiError(403, "没有人员与权限的管理权限，请联系管理员授权")
        return roles

    def require_admin(self, actor, *, message="需要系统管理员角色才能管理同步配置与任务"):
        """业务管理入口复用实时角色校验，不把飞书管理员限定为应急账号。"""
        if not can_manage_access(self.roles_of(actor)):
            raise ApiError(403, message)

    def revoke_sessions(self, actor):
        with self.lock:
            self.sessions = {
                token: session for token, session in self.sessions.items() if session[0] != actor
            }

    def logout(self, session_token):
        with self.lock:
            self.sessions.pop(session_token, None)
