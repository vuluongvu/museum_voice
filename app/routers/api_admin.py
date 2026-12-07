"""Các API quản trị: đăng nhập, CRUD hiện vật, upload ảnh/âm thanh, tạo sẵn audio, thống kê và cài đặt TTS."""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status

from app.auth import (
    SESSION_COOKIE_NAME,
    create_session_token,
    require_admin_api,
    verify_credentials,
)
from app.config import AUDIO_CACHE_DIR, PORT, STATIC_DIR, UPLOADS_DIR, detect_lan_ip, resolve_static_path
from app.database import db_session, get_settings, row_to_artifact, update_settings
from app.models import (
    ArtifactCreate,
    ArtifactUpdate,
    LoginRequest,
    SettingsUpdate,
    TTSTestRequest,
)
from app.services.tts import (
    DEFAULT_VOICES_BY_REGION,
    PROVIDER_LABEL,
    TTSSynthesisError,
    get_artifact_audio_status,
    get_female_voice_options,
    is_valid_female_voice,
    synthesize_artifact_audio,
    synthesize_sample_text,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".svg"}
ALLOWED_AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".m4a"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def slugify_vi(text: str) -> str:
    """Chuyển chuỗi tiếng Việt có dấu thành slug URL thân thiện."""
    normalized = text.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", normalized)
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug or f"hien-vat-{uuid.uuid4().hex[:6]}"


def _mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 6:
        return "*" * len(value)
    return f"{value[:3]}{'*' * min(10, len(value) - 6)}{value[-3:]}"


@router.post("/login")
def admin_login(payload: LoginRequest, response: Response) -> dict:
    if not verify_credentials(payload.username, payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tên đăng nhập hoặc mật khẩu không đúng.",
        )
    token = create_session_token(payload.username.strip())
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 12,
        path="/",
    )
    return {"ok": True, "username": payload.username.strip()}


@router.post("/logout")
def admin_logout(response: Response) -> dict:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def admin_me(username: str = Depends(require_admin_api)) -> dict:
    return {"username": username}


@router.get("/stats")
def get_admin_stats(_: str = Depends(require_admin_api)) -> dict:
    with db_session() as conn:
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total_artifacts,
                SUM(CASE WHEN is_published = 1 THEN 1 ELSE 0 END) AS published_artifacts,
                COALESCE(SUM(view_count), 0) AS total_views
            FROM artifacts
            """
        ).fetchone()

        region_rows = conn.execute(
            """
            SELECT region, COUNT(*) AS cnt
            FROM listen_logs
            GROUP BY region
            """
        ).fetchall()
        region_counts = {"north": 0, "central": 0, "south": 0}
        for row in region_rows:
            if row["region"] in region_counts:
                region_counts[row["region"]] = row["cnt"]

        total_listens = sum(region_counts.values())

        cache_count_row = conn.execute(
            "SELECT COUNT(*) AS cnt, SUM(CASE WHEN is_custom = 1 THEN 1 ELSE 0 END) AS custom_cnt FROM audio_cache"
        ).fetchone()

        top_artifacts = conn.execute(
            """
            SELECT id, code, slug, name, ethnic_group, gallery_room, view_count
            FROM artifacts
            ORDER BY view_count DESC, id ASC
            LIMIT 5
            """
        ).fetchall()

        recent_logs = conn.execute(
            """
            SELECT l.id, l.region, l.provider, l.created_at, a.name AS artifact_name, a.code AS artifact_code
            FROM listen_logs l
            JOIN artifacts a ON a.id = l.artifact_id
            ORDER BY l.id DESC
            LIMIT 10
            """
        ).fetchall()

        return {
            "total_artifacts": totals["total_artifacts"] or 0,
            "published_artifacts": totals["published_artifacts"] or 0,
            "total_views": totals["total_views"] or 0,
            "total_listens": total_listens,
            "region_counts": region_counts,
            "cached_audio_count": cache_count_row["cnt"] or 0,
            "custom_audio_count": cache_count_row["custom_cnt"] or 0,
            "top_artifacts": [dict(r) for r in top_artifacts],
            "recent_logs": [dict(r) for r in recent_logs],
        }


@router.get("/artifacts")
def admin_list_artifacts(_: str = Depends(require_admin_api)) -> dict:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM artifacts ORDER BY id DESC").fetchall()
        items = []
        for row in rows:
            art = row_to_artifact(row)
            art["audio_status"] = get_artifact_audio_status(conn, art)
            items.append(art)
        return {"items": items, "total": len(items)}


@router.post("/artifacts", status_code=status.HTTP_201_CREATED)
def admin_create_artifact(
    payload: ArtifactCreate,
    _: str = Depends(require_admin_api),
) -> dict:
    now = _utc_now()
    slug = slugify_vi(payload.slug or payload.name)
    with db_session() as conn:
        # Đảm bảo slug duy nhất
        existing_slug = conn.execute("SELECT id FROM artifacts WHERE slug = ?", (slug,)).fetchone()
        if existing_slug:
            slug = f"{slug}-{uuid.uuid4().hex[:4]}"

        try:
            cur = conn.execute(
                """
                INSERT INTO artifacts (
                    code, slug, name, ethnic_group, language_family, gallery_room,
                    era, material, origin, dimensions, short_desc, narration_text,
                    highlights, image_url, is_published, view_count, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    payload.code.strip().upper(),
                    slug,
                    payload.name.strip(),
                    payload.ethnic_group.strip(),
                    payload.language_family.strip(),
                    payload.gallery_room.strip(),
                    payload.era.strip(),
                    payload.material.strip(),
                    payload.origin.strip(),
                    payload.dimensions.strip(),
                    payload.short_desc.strip(),
                    payload.narration_text.strip(),
                    json.dumps([h.strip() for h in payload.highlights if h.strip()], ensure_ascii=False),
                    payload.image_url.strip() or "/static/images/artifacts/default.svg",
                    1 if payload.is_published else 0,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=400,
                detail="Mã kiểm kê hoặc slug hiện vật đã tồn tại.",
            ) from exc

        row = conn.execute("SELECT * FROM artifacts WHERE id = ?", (cur.lastrowid,)).fetchone()
        art = row_to_artifact(row)
        art["audio_status"] = get_artifact_audio_status(conn, art)
        return {"artifact": art}


@router.put("/artifacts/{artifact_id}")
def admin_update_artifact(
    artifact_id: int,
    payload: ArtifactUpdate,
    _: str = Depends(require_admin_api),
) -> dict:
    with db_session() as conn:
        existing_row = conn.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
        if not existing_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy hiện vật.")

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            art = row_to_artifact(existing_row)
            art["audio_status"] = get_artifact_audio_status(conn, art)
            return {"artifact": art}

        if "code" in updates and updates["code"] is not None:
            updates["code"] = updates["code"].strip().upper()
        if "slug" in updates and updates["slug"] is not None:
            updates["slug"] = slugify_vi(updates["slug"])
        if "highlights" in updates and updates["highlights"] is not None:
            updates["highlights"] = json.dumps(
                [h.strip() for h in updates["highlights"] if h.strip()],
                ensure_ascii=False,
            )
        if "is_published" in updates and updates["is_published"] is not None:
            updates["is_published"] = 1 if updates["is_published"] else 0

        updates["updated_at"] = _utc_now()

        columns = ", ".join(f"{col} = ?" for col in updates.keys())
        values = list(updates.values()) + [artifact_id]
        try:
            conn.execute(f"UPDATE artifacts SET {columns} WHERE id = ?", values)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=400,
                detail="Mã kiểm kê hoặc slug trùng với hiện vật khác.",
            ) from exc

        row = conn.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
        art = row_to_artifact(row)
        art["audio_status"] = get_artifact_audio_status(conn, art)
        return {"artifact": art}


@router.delete("/artifacts/{artifact_id}")
def admin_delete_artifact(artifact_id: int, _: str = Depends(require_admin_api)) -> dict:
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Không tìm thấy hiện vật.")
        conn.execute("DELETE FROM artifacts WHERE id = ?", (artifact_id,))
        return {"ok": True}


@router.post("/upload-image")
async def admin_upload_image(
    file: UploadFile = File(...),
    _: str = Depends(require_admin_api),
) -> dict:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Định dạng ảnh không hợp lệ. Chỉ chấp nhận: {', '.join(sorted(ALLOWED_IMAGE_EXTS))}",
        )
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Dung lượng ảnh vượt quá 10MB.")

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"img_{uuid.uuid4().hex[:12]}{ext}"
    target = UPLOADS_DIR / filename
    target.write_bytes(content)
    return {"image_url": f"/static/uploads/{filename}"}


@router.post("/artifacts/{artifact_id}/upload-audio")
async def admin_upload_custom_audio(
    artifact_id: int,
    region: str = Form(...),
    file: UploadFile = File(...),
    _: str = Depends(require_admin_api),
) -> dict:
    if region not in ("north", "central", "south"):
        raise HTTPException(status_code=400, detail="Vùng miền phải là north, central hoặc south.")

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_AUDIO_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Định dạng âm thanh không hợp lệ. Chỉ chấp nhận: {', '.join(sorted(ALLOWED_AUDIO_EXTS))}",
        )
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES * 2:
        raise HTTPException(status_code=400, detail="Dung lượng file âm thanh vượt quá 20MB.")

    with db_session() as conn:
        row = conn.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy hiện vật.")

        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"audio_{row['slug']}_{region}_{uuid.uuid4().hex[:8]}{ext}"
        target = UPLOADS_DIR / filename
        target.write_bytes(content)
        static_url = f"/static/uploads/{filename}"

        # Xóa bản custom cũ cho cùng hiện vật & vùng miền (nếu có)
        conn.execute(
            "DELETE FROM audio_cache WHERE artifact_id = ? AND region = ? AND is_custom = 1",
            (artifact_id, region),
        )
        conn.execute(
            """
            INSERT INTO audio_cache (
                artifact_id, region, gender, provider, voice_id, text_hash, file_path, is_custom, created_at
            ) VALUES (?, ?, 'female', 'custom', 'museum-recorded', ?, ?, 1, ?)
            """,
            (artifact_id, region, f"custom-{uuid.uuid4().hex[:8]}", static_url, _utc_now()),
        )
        return {"ok": True, "region": region, "audio_url": static_url}


@router.delete("/artifacts/{artifact_id}/custom-audio/{region}")
def admin_delete_custom_audio(
    artifact_id: int,
    region: str,
    _: str = Depends(require_admin_api),
) -> dict:
    if region not in ("north", "central", "south"):
        raise HTTPException(status_code=400, detail="Vùng miền không hợp lệ.")
    with db_session() as conn:
        conn.execute(
            "DELETE FROM audio_cache WHERE artifact_id = ? AND region = ? AND is_custom = 1",
            (artifact_id, region),
        )
        return {"ok": True}


@router.post("/artifacts/{artifact_id}/pregenerate")
async def admin_pregenerate_3_regions(
    artifact_id: int,
    _: str = Depends(require_admin_api),
) -> dict:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
        artifact = row_to_artifact(row)
        if not artifact:
            raise HTTPException(status_code=404, detail="Không tìm thấy hiện vật.")

        results = {}
        for region in ("north", "central", "south"):
            try:
                results[region] = await synthesize_artifact_audio(
                    conn=conn,
                    artifact=artifact,
                    region=region,
                    force_regenerate=False,
                )
            except TTSSynthesisError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc

        return {"ok": True, "results": results}


@router.get("/settings")
def admin_get_settings(request: Request, _: str = Depends(require_admin_api)) -> dict:
    with db_session() as conn:
        settings = get_settings(conn)
        lan_url = f"http://{detect_lan_ip()}:{PORT}"
        voice_north = settings.get("voice_north", DEFAULT_VOICES_BY_REGION["north"])
        voice_central = settings.get("voice_central", DEFAULT_VOICES_BY_REGION["central"])
        voice_south = settings.get("voice_south", DEFAULT_VOICES_BY_REGION["south"])
        return {
            "provider_label": PROVIDER_LABEL,
            "base_url": settings.get("base_url", ""),
            "voice_north": voice_north if is_valid_female_voice("north", voice_north) else DEFAULT_VOICES_BY_REGION["north"],
            "voice_central": voice_central if is_valid_female_voice("central", voice_central) else DEFAULT_VOICES_BY_REGION["central"],
            "voice_south": voice_south if is_valid_female_voice("south", voice_south) else DEFAULT_VOICES_BY_REGION["south"],
            "female_voice_options": get_female_voice_options(),
            "viettel_api_token_masked": _mask_secret(settings.get("viettel_api_token", "")),
            "has_viettel_api_token": bool(settings.get("viettel_api_token", "")),
            "detected_lan_url": lan_url,
            "request_origin": str(request.base_url).rstrip("/"),
        }


@router.put("/settings")
def admin_update_settings(
    payload: SettingsUpdate,
    _: str = Depends(require_admin_api),
) -> dict:
    updates: dict[str, str] = {}
    if payload.base_url is not None:
        updates["base_url"] = payload.base_url.strip().rstrip("/")

    for region, field_val in (
        ("north", payload.voice_north),
        ("central", payload.voice_central),
        ("south", payload.voice_south),
    ):
        if field_val is not None and field_val.strip():
            clean_voice = field_val.strip()
            if not is_valid_female_voice(region, clean_voice):
                raise HTTPException(
                    status_code=400,
                    detail=f"Mã giọng nữ '{clean_voice}' không hợp lệ cho vùng {region}.",
                )
            updates[f"voice_{region}"] = clean_voice

    # Chỉ cập nhật token khi người dùng nhập chuỗi mới (tránh ghi đè bằng chuỗi rỗng khi để trống form)
    if payload.viettel_api_token is not None and payload.viettel_api_token.strip() != "":
        updates["viettel_api_token"] = payload.viettel_api_token.strip()

    with db_session() as conn:
        if updates:
            update_settings(conn, updates)
        return {"ok": True}


@router.post("/tts/test")
async def admin_test_tts(
    payload: TTSTestRequest,
    _: str = Depends(require_admin_api),
) -> dict:
    if payload.voice_id and payload.voice_id.strip():
        if not is_valid_female_voice(payload.region, payload.voice_id.strip()):
            raise HTTPException(
                status_code=400,
                detail=f"Mã giọng nữ '{payload.voice_id}' không hợp lệ cho vùng {payload.region}.",
            )
    with db_session() as conn:
        try:
            return await synthesize_sample_text(
                conn=conn,
                text=payload.text,
                region=payload.region,
                voice_id=payload.voice_id.strip() if payload.voice_id else None,
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Không thể thử giọng: {exc}") from exc


@router.post("/cache/clear")
def admin_clear_tts_cache(_: str = Depends(require_admin_api)) -> dict:
    removed = 0
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, file_path FROM audio_cache WHERE is_custom = 0"
        ).fetchall()
        for row in rows:
            path = resolve_static_path(row["file_path"])
            if path.exists() and path.is_file():
                path.unlink()
                removed += 1
        conn.execute("DELETE FROM audio_cache WHERE is_custom = 0")

    # Dọn thêm các file thử nghiệm _test_*.mp3
    if AUDIO_CACHE_DIR.exists():
        for f in AUDIO_CACHE_DIR.glob("_test_*.mp3"):
            f.unlink(missing_ok=True)
            removed += 1

    return {"ok": True, "removed_files": removed}
