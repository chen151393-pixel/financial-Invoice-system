"""部署换版时，入口与缺失资源均不可被缓存，静态错误不回退成 HTML。"""

from types import SimpleNamespace

import pytest
from backend.core.frontend import create_router
from backend.core.middleware import RequestGuard, register_error_handlers
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def static_client(tmp_path):
    (tmp_path / "index.html").write_text('<script src="/assets/entry-new.js"></script>', encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "entry-new.js").write_text("export {};", encoding="utf-8")
    app = FastAPI()
    register_error_handlers(app)
    app.add_middleware(RequestGuard, secure=False)
    app.include_router(create_router(SimpleNamespace(web_root=tmp_path)))
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("method", ["get", "head"])
@pytest.mark.parametrize("path", ["/", "/index.html", "/matching/123?tab=linked", "/assets/entry-new.js"])
def test_entry_and_assets_do_not_use_stale_cache(static_client, method, path):
    response = getattr(static_client, method)(path)
    assert response.status_code == 200
    assert response.headers.get_list("cache-control") == ["no-store"]


@pytest.mark.parametrize("path", ["/assets/MatchingWorkspacePage-old.js", "/assets/page-old.css"])
def test_missing_chunks_are_uncached_404_instead_of_html(static_client, path):
    response = static_client.get(path)
    assert response.status_code == 404
    assert response.headers.get_list("cache-control") == ["no-store"]
    assert response.headers["content-type"].startswith("application/json")
