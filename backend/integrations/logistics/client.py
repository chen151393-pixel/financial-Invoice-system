"""固定地址、独立 Bearer 密钥；不跟随重定向，不记录上游正文或凭据。"""

from urllib.parse import urlsplit

import httpx

from backend.core.errors import ApiError


class LogisticsClient:
    def __init__(self, settings, transport=None):
        self.base_url = settings.logistics_base_url.rstrip("/")
        self.token = settings.logistics_api_token
        self.transport = transport

    def blocker(self):
        try:
            parts = urlsplit(self.base_url)
            port = parts.port
        except ValueError:
            return "物流基础域名或端口格式无效，请核对 LOGISTICS_BASE_URL"
        if port is not None and not 1 <= port <= 65535:
            return "物流基础域名端口无效"
        if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            return "请配置物流系统基础域名 LOGISTICS_BASE_URL"
        if parts.path not in ("", "/") or not (
            parts.scheme == "https"
            or (parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1"))
        ):
            return "物流基础域名须使用 HTTPS；仅本机开发允许 HTTP，地址不含接口路径"
        if len(self.token.strip()) < 32:
            return "请配置至少 32 字符的物流独立密钥 LOGISTICS_CUSTOMS_API_TOKEN"
        return None

    def page(self, container_no, limit, cursor, start_date=None, end_date=None):
        if reason := self.blocker():
            raise ApiError(503, reason)
        params = {"limit": limit}
        if container_no:
            params["containerNo"] = container_no
        if cursor is not None:
            params["cursor"] = cursor
        if start_date is not None:
            params["startDate"] = start_date
            params["endDate"] = end_date
        try:
            with httpx.Client(
                transport=self.transport, timeout=30, follow_redirects=False, trust_env=False
            ) as client:
                response = client.get(
                    f"{self.base_url}/api/open/v1/customs/declarations",
                    params=params,
                    headers={"Authorization": f"Bearer {self.token}", "Cache-Control": "no-store"},
                )
        except (httpx.HTTPError, httpx.InvalidURL):
            raise ApiError(502, "物流服务连接失败，本轮未完成；稍后重新拉取") from None
        if response.status_code != 200:
            try:
                failure = response.json()
            except ValueError:
                failure = None
            code = failure.get("code") if isinstance(failure, dict) else None
            if response.status_code == 401 and code != "UNAUTHORIZED":
                raise ApiError(
                    502,
                    "物流返回非标准 401，未包含约定的 UNAUTHORIZED 错误码；请核对开放接口版本和登录拦截配置",
                )
            unavailable = {
                "CUSTOMS_FINAL_SCHEMA_REQUIRED": "物流报关最终版本两表结构未升级，请管理员审核并人工执行两表 SQL；同时核对应用与侧车部署版本",
                "API_NOT_CONFIGURED": "物流接口未启用，请在物流侧配置至少 32 字符的独立密钥并重启",
                "CUSTOMS_DECLARATION_SCHEMA_REQUIRED": "物流仍返回旧版结构错误码，请升级应用和侧车至两表最终版本后再联调",
                "SERVICE_UNAVAILABLE": "物流数据服务暂不可用，本轮未对账；稍后重新拉取",
            }
            if response.status_code == 503 and isinstance(code, str) and code in unavailable:
                raise ApiError(502, unavailable[code])
            messages = {
                400: "物流接口拒绝参数或分页游标，请核对接口配置后重新拉取",
                401: "物流接口认证失败，请核对独立密钥",
                503: "物流接口暂不可用，请检查上游密钥、报关最终版本两表结构和服务部署",
            }
            raise ApiError(502, messages.get(response.status_code, "物流接口返回异常状态，本轮未完成"))
        try:
            return response.json()
        except ValueError:
            raise ApiError(502, "物流接口未返回有效 JSON，本轮未完成") from None
