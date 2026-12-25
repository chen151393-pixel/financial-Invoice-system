"""HTTP身份依赖；业务Service不依赖Request。"""

from typing import Annotated

from fastapi import Depends, Request

from .errors import ApiError


def current_owner(request: Request) -> str:
    identity = request.app.state.identity
    principal = {}
    actor = identity.owner(
        authorization=request.headers.get("authorization", ""),
        session_token=request.cookies.get("ns_session"),
        method=request.method,
        origin=request.headers.get("origin"),
        principal=principal,
        expected_context=request.headers.get("x-session-context"),
    )
    request.state.session_user = principal["description"]
    identity.require_api(
        actor, request.method, request.scope["route"].path, pages=request.state.session_user["pages"]
    )
    request.state.business_line = identity.request_line(
        request.state.session_user,
        request.method,
        request.scope["route"].path,
        request.headers.get("x-business-line"),
    )
    return actor


Owner = Annotated[str, Depends(current_owner)]


def current_line(request: Request, owner: Owner) -> str | None:
    return request.state.business_line


BusinessLine = Annotated[str | None, Depends(current_line)]


def current_user(request: Request, owner: Owner) -> dict:
    """本次请求已核验的会话身份与能力，由 identity 计算，不信任前端提交。"""
    return request.state.session_user


CurrentUser = Annotated[dict, Depends(current_user)]


def check_line(line, requested):
    if line is not None and requested != line:
        raise ApiError(403, "请求与当前业务端不一致，请刷新后再试")
