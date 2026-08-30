from __future__ import annotations
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db.session import init_db
from app.deps import startup, shutdown
from app.errors import APIError, api_error_handler
from app.routers import (
    health, sources, manga, chapter, page as page_router,
    library, progress,
    settings as settings_router, extensions, catalog, proxy,
    manga_thumbnail,
    auth,
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await startup()
    try:
        yield
    finally:
        await shutdown()


app = FastAPI(title="Komik Reader", lifespan=lifespan)
# CORS is defense-in-depth; the browser only hits :3000 (Next.js
# rewrite to FastAPI), so cross-origin requests should not occur in
# normal use. We keep the middleware so direct API consumers (curl,
# scripts) still work.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_exception_handler(APIError, api_error_handler)


app.include_router(health.router, prefix="/api")
app.include_router(sources.router, prefix="/api")
app.include_router(manga.router, prefix="/api")
app.include_router(chapter.router, prefix="/api")
app.include_router(page_router.router, prefix="/api")
app.include_router(library.router, prefix="/api")
app.include_router(progress.router, prefix="/api")
app.include_router(settings_router.router, prefix="/api")
app.include_router(extensions.router, prefix="/api")
app.include_router(catalog.router, prefix="/api")
app.include_router(proxy.router, prefix="/api")
app.include_router(manga_thumbnail.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
