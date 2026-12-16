"""Read-only local catalog. No database URL, provider key, ingestion or workspace API."""

import os
import sys
from pathlib import Path

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from github_radar.api.app import _spa_fallback
from github_radar.api.errors import register_exception_handlers
from github_radar.api.routes import catalog


def create(root, dist):
    if not (dist / "index.html").is_file():
        raise ValueError("build the frontend first")
    os.environ["RADAR_CATALOG_POINTER"] = str(root / "data/reranked/public/preview.json")
    os.environ["RADAR_LOCAL_SEARCH"] = str(root / "local")
    os.environ["RADAR_CATALOG_WITHDRAWALS"] = str(root / "data/state/public/revoked.json")
    info = catalog.overview()
    if not info["summary"]["preview"] or not info["textSearch"]:
        raise ValueError("expected private preview with multilingual text index")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    register_exception_handlers(app)
    app.include_router(catalog.router, prefix="/api/v1")

    @app.get("/api/v1/capabilities")
    def capabilities():
        return dict(mode="local", catalog="r11", catalogOnly=True)

    @app.middleware("http")
    async def private(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    app.add_route("/{path:path}", _spa_fallback(dist.resolve()), methods=["GET", "HEAD"])
    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        create(Path(sys.argv[1]).resolve(), Path("web/dist")),
        host="127.0.0.1",
        port=8765,
        access_log=False,
        proxy_headers=False,
    )
