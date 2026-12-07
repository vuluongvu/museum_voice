"""Khởi tạo ứng dụng FastAPI cho Hệ thống Thuyết minh Hiện vật đa giọng đọc."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import AUDIO_CACHE_DIR, STATIC_DIR, UPLOADS_DIR, ensure_directories
from app.database import init_db
from app.routers import api_admin, api_public, pages


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_directories()
    init_db()
    yield


app = FastAPI(
    title="Hệ thống Thuyết minh Hiện vật Đa giọng đọc - Bảo tàng Văn hóa các dân tộc Việt Nam",
    description="Web App thuyết minh tự động qua mã QR với 3 giọng vùng miền Bắc – Trung – Nam",
    version="1.0.0",
    lifespan=lifespan,
)

ensure_directories()
if AUDIO_CACHE_DIR != STATIC_DIR / "audio_cache":
    app.mount("/static/audio_cache", StaticFiles(directory=str(AUDIO_CACHE_DIR)), name="audio_cache")
if UPLOADS_DIR != STATIC_DIR / "uploads":
    app.mount("/static/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(pages.router)
app.include_router(api_public.router)
app.include_router(api_admin.router)
