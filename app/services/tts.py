"""Dịch vụ Viettel AI Text-to-Speech giọng nữ tự nhiên 3 miền Bắc – Trung – Nam và bộ nhớ đệm MP3."""

from __future__ import annotations

import asyncio
import hashlib
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx

from app.config import AUDIO_CACHE_DIR, STATIC_DIR, resolve_static_path
from app.database import get_settings

PROVIDER_ID = "viettel_ai"
PROVIDER_LABEL = "Viettel AI TTS"
CUSTOM_PROVIDER_LABEL = "Ghi âm chuẩn bảo tàng"
DEFAULT_TTS_SPEED = 0.95

REGION_LABELS = {
    "north": "Miền Bắc (Hà Nội)",
    "central": "Miền Trung (Huế)",
    "south": "Miền Nam (TP.HCM)",
}


@dataclass(frozen=True)
class VoicePreset:
    voice_id: str
    voice_label: str


FEMALE_VOICES_BY_REGION: dict[str, tuple[VoicePreset, ...]] = {
    "north": (
        VoicePreset("hn-thaochi", "Thảo Chi · Miền Bắc (Nhẹ nhàng, truyền cảm)"),
        VoicePreset("hn-phuongtrang", "Phương Trang · Miền Bắc (Sáng, thân thiện)"),
        VoicePreset("hn-quynhanh", "Quỳnh Anh · Miền Bắc (Chuẩn mực, rõ ràng)"),
        VoicePreset("hn-thanhha", "Thanh Hà · Miền Bắc (Dịu dàng, ấm áp)"),
        VoicePreset("hn-thanhphuong", "Thanh Phương · Miền Bắc (Trầm ấm, trang trọng)"),
    ),
    "central": (
        VoicePreset("hue-maingoc", "Mai Ngọc · Miền Trung (Giọng Huế trầm ấm)"),
    ),
    "south": (
        VoicePreset("hcm-thuydung", "Thùy Dung · Miền Nam (Nhẹ nhàng, truyền cảm)"),
        VoicePreset("hcm-thuyduyen", "Thùy Duyên · Miền Nam (Mềm mại, thân thiện)"),
        VoicePreset("hcm-diemmy", "Diễm My · Miền Nam (Tròn vành, rõ chữ)"),
        VoicePreset("hcm-phuongly", "Phương Ly · Miền Nam (Trẻ trung, sinh động)"),
        VoicePreset("hn-leyen", "Lê Yến · Miền Nam (Ấm áp, tự nhiên)"),
    ),
}

DEFAULT_VOICES_BY_REGION: dict[str, str] = {
    "north": "hn-thaochi",
    "central": "hue-maingoc",
    "south": "hcm-thuydung",
}

VOICE_SETTING_KEYS: dict[str, str] = {
    "north": "voice_north",
    "central": "voice_central",
    "south": "voice_south",
}

_VOICE_LOOKUP: dict[tuple[str, str], VoicePreset] = {
    (region, preset.voice_id): preset
    for region, presets in FEMALE_VOICES_BY_REGION.items()
    for preset in presets
}


def is_valid_female_voice(region: str, voice_id: str) -> bool:
    """Kiểm tra mã giọng nữ có thuộc danh mục hợp lệ của vùng miền tương ứng hay không."""
    return (region, voice_id) in _VOICE_LOOKUP


def get_female_voice_options() -> dict[str, list[dict[str, str]]]:
    """Trả về danh sách lựa chọn giọng nữ theo từng vùng miền cho trang Quản trị."""
    return {
        region: [{"voice_id": p.voice_id, "voice_label": p.voice_label} for p in presets]
        for region, presets in FEMALE_VOICES_BY_REGION.items()
    }


def resolve_voice_preset(
    region: str,
    voice_id: Optional[str] = None,
    settings: Optional[dict[str, str]] = None,
) -> VoicePreset:
    """Xác định preset giọng nữ phù hợp theo vùng miền, ưu tiên voice_id chỉ định rồi tới cấu hình hệ thống."""
    safe_region = region if region in FEMALE_VOICES_BY_REGION else "north"
    if voice_id and (safe_region, voice_id.strip()) in _VOICE_LOOKUP:
        return _VOICE_LOOKUP[(safe_region, voice_id.strip())]

    if settings:
        setting_key = VOICE_SETTING_KEYS[safe_region]
        configured = (settings.get(setting_key) or "").strip()
        if configured and (safe_region, configured) in _VOICE_LOOKUP:
            return _VOICE_LOOKUP[(safe_region, configured)]

    default_id = DEFAULT_VOICES_BY_REGION[safe_region]
    return _VOICE_LOOKUP[(safe_region, default_id)]


class TTSSynthesisError(RuntimeError):
    """Lỗi khi gọi dịch vụ tổng hợp giọng nói Viettel AI."""


class ViettelAITTSProvider:
    """Client gọi API Viettel AI Speech Synthesis hỗ trợ giọng nữ tự nhiên 3 miền Bắc – Trung – Nam."""

    provider_id = PROVIDER_ID
    ENDPOINT = "https://viettelai.vn/tts/speech_synthesis"

    def __init__(self, token: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> None:
        self.token = token.strip()
        self.transport = transport

    def get_voice_preset(self, region: str, voice_id: Optional[str] = None) -> VoicePreset:
        return resolve_voice_preset(region, voice_id=voice_id)

    async def synthesize_bytes(
        self,
        text: str,
        region: str,
        voice_id: Optional[str] = None,
    ) -> tuple[bytes, VoicePreset]:
        if not self.token:
            raise TTSSynthesisError(
                "Chưa cấu hình Viettel AI Token. Vui lòng vào Quản trị (/admin) → Cài đặt Viettel AI để nhập Token."
            )

        preset = self.get_voice_preset(region, voice_id=voice_id)
        body = {
            "text": text,
            "voice": preset.voice_id,
            "speed": DEFAULT_TTS_SPEED,
            "tts_return_option": 3,  # 3 = MP3
            "token": self.token,
            "without_filter": False,
        }

        async with httpx.AsyncClient(timeout=30.0, transport=self.transport) as client:
            resp = await client.post(
                self.ENDPOINT,
                json=body,
                headers={"accept": "*/*", "Content-Type": "application/json"},
            )

        content_type = (resp.headers.get("content-type") or "").lower()
        if resp.status_code >= 400:
            raise TTSSynthesisError(f"Viettel AI lỗi HTTP {resp.status_code}: {resp.text[:200]}")

        # Một số trường hợp Viettel AI trả về JSON thông báo lỗi (token sai/hết ký tự) kèm HTTP 200
        if "application/json" in content_type or resp.content.lstrip().startswith(b"{"):
            try:
                err_payload = resp.json()
                msg = err_payload.get("message") or err_payload.get("detail") or str(err_payload)
            except Exception:
                msg = resp.text[:200]
            raise TTSSynthesisError(f"Viettel AI từ chối yêu cầu: {msg}")

        if not resp.content or len(resp.content) < 256:
            raise TTSSynthesisError("Viettel AI trả về dữ liệu âm thanh không hợp lệ.")

        return resp.content, preset


_SYNTHESIS_LOCKS: dict[tuple[Any, ...], asyncio.Lock] = {}


def _get_lock(key: tuple[Any, ...]) -> asyncio.Lock:
    loop_key = (id(asyncio.get_running_loop()), *key)
    lock = _SYNTHESIS_LOCKS.get(loop_key)
    if lock is None:
        lock = asyncio.Lock()
        _SYNTHESIS_LOCKS[loop_key] = lock
    return lock


def compute_text_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]


def _get_viettel_provider(conn: sqlite3.Connection) -> ViettelAITTSProvider:
    settings = get_settings(conn)
    token = settings.get("viettel_api_token", "").strip()
    return ViettelAITTSProvider(token=token)


def _static_url_to_path(static_url: str) -> Path:
    return resolve_static_path(static_url)


def _write_audio_atomic(target_path: Path, data: bytes) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, target_path)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


async def synthesize_artifact_audio(
    conn: sqlite3.Connection,
    artifact: dict[str, Any],
    region: str = "north",
    force_regenerate: bool = False,
) -> dict[str, Any]:
    """Sinh qua Viettel AI TTS (giọng nữ tự nhiên) hoặc lấy từ bộ nhớ đệm MP3 theo vùng miền."""
    artifact_id = artifact["id"]
    slug = artifact["slug"]
    text = artifact["narration_text"].strip()

    # 1. Ưu tiên bản thu âm thật do bảo tàng tải lên (nếu có)
    custom_row = conn.execute(
        """
        SELECT * FROM audio_cache
        WHERE artifact_id = ? AND region = ? AND is_custom = 1
        ORDER BY id DESC LIMIT 1
        """,
        (artifact_id, region),
    ).fetchone()
    if custom_row and _static_url_to_path(custom_row["file_path"]).exists():
        return {
            "audio_url": custom_row["file_path"],
            "region": region,
            "region_label": REGION_LABELS[region],
            "provider": "custom",
            "provider_label": CUSTOM_PROVIDER_LABEL,
            "voice_id": "museum-recorded",
            "voice_label": f"Bản thu âm bảo tàng · {REGION_LABELS[region]}",
            "cached": True,
            "is_custom": True,
            "notice": None,
        }

    settings = get_settings(conn)
    provider = ViettelAITTSProvider(token=settings.get("viettel_api_token", "").strip())
    preset = resolve_voice_preset(region, settings=settings)
    text_hash = compute_text_hash(text)

    lock = _get_lock((artifact_id, region, preset.voice_id))
    async with lock:
        if not force_regenerate:
            cached_row = conn.execute(
                """
                SELECT * FROM audio_cache
                WHERE artifact_id = ? AND region = ? AND gender = 'female'
                  AND provider = ? AND voice_id = ? AND text_hash = ? AND is_custom = 0
                """,
                (artifact_id, region, PROVIDER_ID, preset.voice_id, text_hash),
            ).fetchone()
            if cached_row and _static_url_to_path(cached_row["file_path"]).exists():
                return {
                    "audio_url": cached_row["file_path"],
                    "region": region,
                    "region_label": REGION_LABELS[region],
                    "provider": PROVIDER_ID,
                    "provider_label": PROVIDER_LABEL,
                    "voice_id": preset.voice_id,
                    "voice_label": preset.voice_label,
                    "cached": True,
                    "is_custom": False,
                    "notice": None,
                }

        try:
            audio_bytes, used_preset = await provider.synthesize_bytes(
                text,
                region,
                voice_id=preset.voice_id,
            )
        except TTSSynthesisError:
            raise
        except Exception as exc:
            raise TTSSynthesisError(f"Lỗi kết nối Viettel AI TTS: {exc}") from exc

        filename = f"{slug}_{region}_{used_preset.voice_id}_{text_hash}.mp3"
        target_path = AUDIO_CACHE_DIR / filename
        _write_audio_atomic(target_path, audio_bytes)
        static_url = f"/static/audio_cache/{filename}"

        conn.execute(
            """
            INSERT INTO audio_cache (
                artifact_id, region, gender, provider, voice_id, text_hash, file_path, is_custom, created_at
            ) VALUES (?, ?, 'female', ?, ?, ?, ?, 0, ?)
            ON CONFLICT(artifact_id, region, gender, provider, text_hash)
            DO UPDATE SET file_path = excluded.file_path, voice_id = excluded.voice_id, created_at = excluded.created_at
            """,
            (
                artifact_id,
                region,
                PROVIDER_ID,
                used_preset.voice_id,
                text_hash,
                static_url,
                _utc_now(),
            ),
        )
        conn.commit()

        return {
            "audio_url": static_url,
            "region": region,
            "region_label": REGION_LABELS[region],
            "provider": PROVIDER_ID,
            "provider_label": PROVIDER_LABEL,
            "voice_id": used_preset.voice_id,
            "voice_label": used_preset.voice_label,
            "cached": False,
            "is_custom": False,
            "notice": None,
        }


async def synthesize_sample_text(
    conn: sqlite3.Connection,
    text: str,
    region: str = "north",
    voice_id: Optional[str] = None,
) -> dict[str, Any]:
    """Tổng hợp 1 đoạn câu thử nghiệm bằng Viettel AI TTS (giọng nữ) trong trang Quản trị."""
    settings = get_settings(conn)
    provider = ViettelAITTSProvider(token=settings.get("viettel_api_token", "").strip())
    preset = resolve_voice_preset(region, voice_id=voice_id, settings=settings)
    audio_bytes, used_preset = await provider.synthesize_bytes(
        text.strip(),
        region,
        voice_id=preset.voice_id,
    )
    sample_hash = compute_text_hash(f"{PROVIDER_ID}:{region}:{used_preset.voice_id}:{text}")
    filename = f"_test_{region}_{used_preset.voice_id}_{sample_hash}.mp3"
    target_path = AUDIO_CACHE_DIR / filename
    _write_audio_atomic(target_path, audio_bytes)
    return {
        "audio_url": f"/static/audio_cache/{filename}",
        "provider": PROVIDER_ID,
        "provider_label": PROVIDER_LABEL,
        "voice_id": used_preset.voice_id,
        "voice_label": used_preset.voice_label,
        "notice": None,
    }


def get_artifact_audio_status(conn: sqlite3.Connection, artifact: dict[str, Any]) -> dict[str, Any]:
    """Trả về trạng thái cache Viettel AI & bản thu bảo tàng của 3 miền cho 1 hiện vật."""
    settings = get_settings(conn)
    text_hash = compute_text_hash(artifact["narration_text"])
    rows = conn.execute(
        "SELECT * FROM audio_cache WHERE artifact_id = ?",
        (artifact["id"],),
    ).fetchall()

    status_by_region: dict[str, dict[str, Any]] = {
        region: {"has_custom": False, "custom_url": None, "cached_providers": []}
        for region in ("north", "central", "south")
    }
    for row in rows:
        reg = row["region"]
        if reg not in status_by_region:
            continue
        if not _static_url_to_path(row["file_path"]).exists():
            continue
        if row["is_custom"]:
            status_by_region[reg]["has_custom"] = True
            status_by_region[reg]["custom_url"] = row["file_path"]
        elif (
            row["provider"] == PROVIDER_ID
            and row["gender"] == "female"
            and row["text_hash"] == text_hash
            and row["voice_id"] == resolve_voice_preset(reg, settings=settings).voice_id
        ):
            status_by_region[reg]["cached_providers"].append(
                {
                    "provider": row["provider"],
                    "voice_id": row["voice_id"],
                    "audio_url": row["file_path"],
                }
            )
    return status_by_region
