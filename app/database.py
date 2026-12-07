"""Quản lý kết nối SQLite, khởi tạo schema và dữ liệu ban đầu."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, Optional

from app.config import (
    DB_PATH,
    ENV_VIETTEL_API_TOKEN,
    ensure_directories,
    get_default_base_url,
)
from app.seed_data import SEED_ARTIFACTS


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_connection() -> sqlite3.Connection:
    """Mở kết nối SQLite với row_factory dạng dict-like và bật foreign keys."""
    ensure_directories()
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    """Context manager tự động commit/rollback và đóng kết nối."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Tạo bảng, thiết lập cấu hình mặc định và nạp dữ liệu mẫu nếu CSDL trống."""
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS artifacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                slug TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                ethnic_group TEXT NOT NULL,
                language_family TEXT NOT NULL DEFAULT '',
                gallery_room TEXT NOT NULL,
                era TEXT NOT NULL DEFAULT '',
                material TEXT NOT NULL DEFAULT '',
                origin TEXT NOT NULL DEFAULT '',
                dimensions TEXT NOT NULL DEFAULT '',
                short_desc TEXT NOT NULL,
                narration_text TEXT NOT NULL,
                highlights TEXT NOT NULL DEFAULT '[]',
                image_url TEXT NOT NULL DEFAULT '/static/images/artifacts/default.svg',
                is_published INTEGER NOT NULL DEFAULT 1,
                view_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audio_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                artifact_id INTEGER NOT NULL,
                region TEXT NOT NULL CHECK (region IN ('north', 'central', 'south')),
                gender TEXT NOT NULL DEFAULT 'female' CHECK (gender IN ('female', 'male')),
                provider TEXT NOT NULL,
                voice_id TEXT NOT NULL,
                text_hash TEXT NOT NULL,
                file_path TEXT NOT NULL,
                is_custom INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (artifact_id) REFERENCES artifacts(id) ON DELETE CASCADE,
                UNIQUE (artifact_id, region, gender, provider, text_hash)
            );

            CREATE INDEX IF NOT EXISTS idx_audio_cache_lookup
                ON audio_cache(artifact_id, region, is_custom);

            CREATE TABLE IF NOT EXISTS listen_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                artifact_id INTEGER NOT NULL,
                region TEXT NOT NULL CHECK (region IN ('north', 'central', 'south')),
                provider TEXT NOT NULL DEFAULT 'viettel_ai',
                created_at TEXT NOT NULL,
                FOREIGN KEY (artifact_id) REFERENCES artifacts(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        now = _utc_now()
        default_settings = {
            "base_url": get_default_base_url(),
            "voice_north": "hn-thaochi",
            "voice_central": "hue-maingoc",
            "voice_south": "hcm-thuydung",
            "viettel_api_token": ENV_VIETTEL_API_TOKEN,
        }
        for key, value in default_settings.items():
            conn.execute(
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO NOTHING
                """,
                (key, value, now),
            )

        # Dọn cấu hình cũ (giữ nguyên viettel_api_token, base_url và bản thu tùy chỉnh)
        conn.execute(
            "DELETE FROM app_settings WHERE key IN ('tts_provider', 'fpt_api_key', 'vbee_api_token', 'vbee_app_id', 'default_gender')"
        )
        conn.execute(
            "DELETE FROM audio_cache WHERE (provider != 'viettel_ai' OR gender != 'female') AND is_custom = 0"
        )

        count_row = conn.execute("SELECT COUNT(*) AS cnt FROM artifacts").fetchone()
        if count_row["cnt"] == 0:
            seed_artifacts(conn)


def seed_artifacts(conn: sqlite3.Connection) -> None:
    """Nạp 8 hiện vật mẫu tiêu biểu của Bảo tàng Văn hóa các dân tộc Việt Nam."""
    now = _utc_now()
    for item in SEED_ARTIFACTS:
        conn.execute(
            """
            INSERT INTO artifacts (
                code, slug, name, ethnic_group, language_family, gallery_room,
                era, material, origin, dimensions, short_desc, narration_text,
                highlights, image_url, is_published, view_count, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                item["code"],
                item["slug"],
                item["name"],
                item["ethnic_group"],
                item["language_family"],
                item["gallery_room"],
                item["era"],
                item["material"],
                item["origin"],
                item["dimensions"],
                item["short_desc"],
                item["narration_text"],
                json.dumps(item["highlights"], ensure_ascii=False),
                item["image_url"],
                item["is_published"],
                now,
                now,
            ),
        )


def row_to_artifact(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
    """Chuyển bản ghi SQLite sang dict chuẩn hóa có parse highlights JSON."""
    if row is None:
        return None
    data = dict(row)
    try:
        data["highlights"] = json.loads(data.get("highlights") or "[]")
    except json.JSONDecodeError:
        data["highlights"] = []
    data["is_published"] = bool(data.get("is_published", 1))
    return data


def get_settings(conn: sqlite3.Connection) -> dict[str, str]:
    """Đọc toàn bộ bảng app_settings thành dict."""
    rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
    return {row["key"]: row["value"] for row in rows}


def update_settings(conn: sqlite3.Connection, updates: dict[str, str]) -> dict[str, str]:
    """Cập nhật các khóa cấu hình trong app_settings."""
    now = _utc_now()
    for key, value in updates.items():
        conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = excluded.updated_at
            """,
            (key, value, now),
        )
    return get_settings(conn)
