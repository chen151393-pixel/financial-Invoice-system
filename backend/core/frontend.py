"""同域静态页面服务；版本化公开资源可缓存，入口与错误响应不缓存。"""

import re

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from .errors import ApiError

VERSIONED_ASSET = re.compile(r".+-[A-Za-z0-9_-]{8,}\.(?:js|css|woff2?|svg|png|jpe?g|gif|webp|avif|ico)")


def create_router(settings):
    router = APIRouter()

    @router.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def frontend(path: str, request: Request):
        if path == "api" or path.startswith("api/"):
            raise ApiError(404, "接口不存在")
        if any(part.startswith(".") for part in path.replace("\\", "/").split("/")):
            raise ApiError(404, "文件不存在")
        root = settings.web_root.resolve()
        file = (root / path).resolve()
        if not file.is_relative_to(root):
            raise ApiError(404, "文件不存在")
        if not file.is_file():
            if file.suffix:
                raise ApiError(404, "文件不存在")
            file = root / "index.html"
        if not file.is_file():
            raise ApiError(503, "请先执行 npm run build 构建前端（产物位于 frontend/dist）")
        # 仅构建目录内带内容版本的公开资源复用浏览器缓存，HTML 始终读取当前部署入口。
        request.state.public_versioned_asset = (
            file.parent == root / "assets" and VERSIONED_ASSET.fullmatch(file.name) is not None
        )
        return FileResponse(file)

    return router
