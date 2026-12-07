"""Xác thực quản trị viên bằng cookie HMAC-SHA256 an toàn."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Optional

from fastapi import HTTPException, Request, status

from app.config import ADMIN_PASSWORD, ADMIN_USERNAME, SECRET_KEY

SESSION_COOKIE_NAME = "bt_admin_session"
SESSION_TTL_SECONDS = 60 * 60 * 12  # 12 giờ


def verify_credentials(username: str, password: str) -> bool:
    """Kiểm tra tên đăng nhập và mật khẩu bằng phép so sánh hằng số thời gian."""
    user_ok = secrets.compare_digest(username.strip(), ADMIN_USERNAME)
    pass_ok = secrets.compare_digest(password, ADMIN_PASSWORD)
    return user_ok and pass_ok


def create_session_token(username: str) -> str:
    """Tạo token phiên đã ký HMAC-SHA256."""
    issued_at = str(int(time.time()))
    payload = f"{username}:{issued_at}"
    signature = hmac.new(
        SECRET_KEY.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}:{signature}"


def verify_session_token(token: Optional[str]) -> Optional[str]:
    """Xác minh chữ ký và thời hạn token phiên, trả về username nếu hợp lệ."""
    if not token:
        return None
    parts = token.split(":")
    if len(parts) != 3:
        return None
    username, issued_at_str, signature = parts
    payload = f"{username}:{issued_at_str}"
    expected_sig = hmac.new(
        SECRET_KEY.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not secrets.compare_digest(signature, expected_sig):
        return None
    try:
        issued_at = int(issued_at_str)
    except ValueError:
        return None
    if time.time() - issued_at > SESSION_TTL_SECONDS:
        return None
    return username


def get_current_admin(request: Request) -> Optional[str]:
    """Lấy username quản trị đang đăng nhập từ cookie (hoặc None)."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    return verify_session_token(token)


def require_admin_api(request: Request) -> str:
    """Dependency bảo vệ các API quản trị, trả về 401 nếu chưa đăng nhập."""
    username = get_current_admin(request)
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập quản trị viên để thực hiện thao tác này.",
        )
    return username
