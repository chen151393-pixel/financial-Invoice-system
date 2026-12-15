"""登录与退出接口；HTTP元数据在此转换为服务参数。"""

from fastapi import APIRouter, Request, Response

from backend.core.dependencies import Owner

from ..dto.session_dto import Login
from ..vo.session_vo import LoginOptions, SessionInfo

SESSION_COOKIE = "ns_session"


def set_session_cookie(response, token, settings):
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=8 * 3600,
        httponly=True,
        secure=settings.origin.startswith("https://"),
        samesite="strict",
        path="/",
    )


def create_router(service, settings, feishu):
    router = APIRouter(prefix="/api/session", tags=["身份"])

    @router.get("", response_model=SessionInfo)
    def session(request: Request, response: Response, owner: Owner):
        if owner.startswith("user:"):
            response.headers["X-Session-Context"] = service.session_context(request.cookies[SESSION_COOKIE])
        response.headers["Cache-Control"] = "no-store"
        return SessionInfo(authenticated=True, user=request.state.session_user)

    @router.get("/options", response_model=LoginOptions, response_model_exclude_none=True)
    def options():
        """登录页显示哪些登录方式；未登录也可读取，不含任何凭证。"""
        local = service.local_accounts.available()
        return LoginOptions(
            local=local or None,
            feishu=feishu.configured,
            password=local or (settings.admin_password_login and bool(settings.admin_password)),
        )

    @router.post("/local")
    def local_session(request: Request):
        return service.open_local_session(
            origin=request.headers.get("origin"),
            host=request.headers.get("host", ""),
            ip=request.client.host if request.client else "unknown",
            session_token=request.cookies.get(SESSION_COOKIE),
        )

    @router.post("")
    def login(request: Request, response: Response, body: Login):
        token = service.login(
            body.username,
            body.password,
            new_password=body.newPassword,
            confirmation=body.confirmation,
            origin=request.headers.get("origin"),
            ip=request.client.host if request.client else "unknown",
            session_token=request.cookies.get(SESSION_COOKIE),
        )
        set_session_cookie(response, token, settings)
        return {"authenticated": True}

    @router.delete("")
    def logout(request: Request, response: Response, owner: Owner):
        service.logout(request.cookies.get(SESSION_COOKIE))
        response.delete_cookie(
            SESSION_COOKIE,
            path="/",
            httponly=True,
            secure=settings.origin.startswith("https://"),
            samesite="strict",
        )
        return {"authenticated": False}

    return router
