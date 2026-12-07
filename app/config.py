"""Cấu hình trung tâm và phát hiện địa chỉ mạng LAN cho mã QR."""

from __future__ import annotations

import os
import socket
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

VOLUME_DIR = (os.getenv("STORAGE_DIR") or os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or "").strip()
DATA_DIR = Path(VOLUME_DIR) if VOLUME_DIR else BASE_DIR / "data"
DB_PATH = Path(os.getenv("DB_PATH", str(DATA_DIR / "museum.db")))
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
AUDIO_CACHE_DIR = DATA_DIR / "audio_cache" if VOLUME_DIR else STATIC_DIR / "audio_cache"
UPLOADS_DIR = DATA_DIR / "uploads" if VOLUME_DIR else STATIC_DIR / "uploads"
IMAGES_DIR = STATIC_DIR / "images" / "artifacts"

PORT = int(os.getenv("PORT", "8000"))

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "baotang2026")
SECRET_KEY = os.getenv("SECRET_KEY", "baotang-van-hoa-thai-nguyen-secret-2026")

ENV_BASE_URL = os.getenv("BASE_URL", "").strip().rstrip("/")
ENV_VIETTEL_API_TOKEN = os.getenv("VIETTEL_API_TOKEN", "").strip()


def ensure_directories() -> None:
    """Đảm bảo các thư mục dữ liệu và tài nguyên tĩnh tồn tại."""
    for directory in (DATA_DIR, DB_PATH.parent, AUDIO_CACHE_DIR, UPLOADS_DIR, IMAGES_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def resolve_static_path(static_url: str) -> Path:
    """Ánh xạ URL /static/... sang đường dẫn thực tế (hỗ trợ Volume khi deploy)."""
    relative = static_url.lstrip("/")
    if relative.startswith("static/"):
        relative = relative[len("static/"):]
    if relative.startswith("audio_cache/"):
        return AUDIO_CACHE_DIR / relative[len("audio_cache/"):]
    if relative.startswith("uploads/"):
        return UPLOADS_DIR / relative[len("uploads/"):]
    return STATIC_DIR / relative


def detect_lan_ip() -> str:
    """Phát hiện địa chỉ IP LAN cục bộ để điện thoại cùng Wi-Fi có thể quét QR."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(0.5)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()
    return "127.0.0.1"


def get_default_base_url() -> str:
    """Trả về BASE_URL từ môi trường hoặc tự động ghép từ IP LAN."""
    if ENV_BASE_URL:
        return ENV_BASE_URL
    return f"http://{detect_lan_ip()}:{PORT}"
