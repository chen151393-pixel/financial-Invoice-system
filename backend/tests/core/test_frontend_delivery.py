"""版本化资源复用缓存；换版入口、业务接口与缺失资源仍不可缓存。"""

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
    (tmp_path / "assets" / "index-rEoBWPN_.js").write_text("export {};", encoding="utf-8")
    (tmp_path / "assets" / "index-CTzCgjBZ.css").write_text("body {}", encoding="utf-8")
    app = FastAPI()
    register_error_handlers(app)
    app.add_middleware(RequestGuard, secure=False)

    @app.get("/api/cache-boundary")
    def api_cache_boundary():
        from fastapi.responses import JSONResponse

        return JSONResponse({"private": True}, headers={"Cache-Control": "public, max-age=3600"})

    app.include_router(create_router(SimpleNamespace(web_root=tmp_path)))
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("method", ["get", "head"])
@pytest.mark.parametrize("path", ["/", "/index.html", "/matching/123?tab=linked", "/assets/entry-new.js"])
def test_entry_and_assets_do_not_use_stale_cache(static_client, method, path):
    response = getattr(static_client, method)(path)
    assert response.status_code == 200
    assert response.headers.get_list("cache-control") == ["no-store"]


@pytest.mark.parametrize("method", ["get", "head"])
@pytest.mark.parametrize("path", ["/assets/index-rEoBWPN_.js", "/assets/index-CTzCgjBZ.css"])
def test_versioned_assets_are_immutable_without_duplicate_cache_headers(static_client, method, path):
    response = getattr(static_client, method)(path)
    assert response.status_code == 200
    assert response.headers.get_list("cache-control") == ["public, max-age=31536000, immutable"]


def test_partial_asset_and_private_api_have_separate_cache_policies(static_client):
    response = static_client.get("/assets/index-rEoBWPN_.js", headers={"Range": "bytes=0-3"})
    assert response.status_code == 206
    assert response.headers.get_list("cache-control") == ["public, max-age=31536000, immutable"]
    response = static_client.get("/api/cache-boundary")
    assert response.headers.get_list("cache-control") == ["no-store"]
    assert float(response.headers["server-timing"].removeprefix("app;dur=")) >= 0


def test_new_asset_does_not_replace_old_url_and_missing_hash_remains_uncached(static_client):
    current = static_client.get("/assets/index-rEoBWPN_.js")
    missing = static_client.get("/assets/index-abcdefgh.js")
    assert current.status_code == 200
    assert missing.status_code == 404
    assert missing.headers.get_list("cache-control") == ["no-store"]


@pytest.mark.parametrize("path", ["/assets/MatchingWorkspacePage-old.js", "/assets/page-old.css"])
def test_missing_chunks_are_uncached_404_instead_of_html(static_client, path):
    response = static_client.get(path)
    assert response.status_code == 404
    assert response.headers.get_list("cache-control") == ["no-store"]
    assert response.headers["content-type"].startswith("application/json")
