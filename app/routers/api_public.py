"""Các API công khai phục vụ du khách tham quan bảo tàng và quét mã QR."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from app.database import db_session, get_settings, row_to_artifact
from app.models import ListenEvent, TTSRequest
from app.services.qr import generate_qr_png
from app.services.tts import (
    TTSSynthesisError,
    get_artifact_audio_status,
    synthesize_artifact_audio,
)

router = APIRouter(prefix="/api", tags=["public"])


def _get_published_artifact_or_404(conn, slug_or_code: str) -> dict:
    row = conn.execute(
        """
        SELECT * FROM artifacts
        WHERE (slug = ? OR UPPER(code) = UPPER(?)) AND is_published = 1
        LIMIT 1
        """,
        (slug_or_code.strip(), slug_or_code.strip()),
    ).fetchone()
    artifact = row_to_artifact(row)
    if not artifact:
        raise HTTPException(status_code=404, detail="Không tìm thấy hiện vật yêu cầu.")
    return artifact


def resolve_base_url(conn, request: Request) -> str:
    settings = get_settings(conn)
    configured = (settings.get("base_url") or "").strip().rstrip("/")
    if configured:
        return configured
    return str(request.base_url).rstrip("/")


@router.get("/artifacts")
def list_artifacts(
    q: Optional[str] = Query(default=None, description="Từ khóa tìm kiếm tên, mã, dân tộc"),
    gallery: Optional[str] = Query(default=None, description="Lọc theo phòng trưng bày"),
) -> dict:
    with db_session() as conn:
        sql = "SELECT * FROM artifacts WHERE is_published = 1"
        params: list[str] = []
        if gallery and gallery != "all":
            sql += " AND gallery_room = ?"
            params.append(gallery)
        if q and q.strip():
            like = f"%{q.strip()}%"
            sql += (
                " AND (name LIKE ? OR code LIKE ? OR ethnic_group LIKE ? "
                "OR short_desc LIKE ? OR gallery_room LIKE ?)"
            )
            params.extend([like, like, like, like, like])
        sql += " ORDER BY id ASC"
        rows = conn.execute(sql, params).fetchall()
        items = [row_to_artifact(r) for r in rows]
        return {"items": items, "total": len(items)}


@router.get("/meta/galleries")
def list_galleries() -> dict:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT gallery_room, COUNT(*) AS count
            FROM artifacts
            WHERE is_published = 1
            GROUP BY gallery_room
            ORDER BY gallery_room ASC
            """
        ).fetchall()
        return {"galleries": [dict(r) for r in rows]}


@router.get("/artifacts/{slug}")
def get_artifact_detail(slug: str) -> dict:
    with db_session() as conn:
        artifact = _get_published_artifact_or_404(conn, slug)
        audio_status = get_artifact_audio_status(conn, artifact)
        related_rows = conn.execute(
            """
            SELECT id, code, slug, name, ethnic_group, gallery_room, short_desc, image_url, view_count
            FROM artifacts
            WHERE is_published = 1 AND id != ?
            ORDER BY CASE WHEN gallery_room = ? THEN 0 ELSE 1 END, id ASC
            LIMIT 4
            """,
            (artifact["id"], artifact["gallery_room"]),
        ).fetchall()
        return {
            "artifact": artifact,
            "audio_status": audio_status,
            "related": [dict(r) for r in related_rows],
        }


@router.post("/artifacts/{slug}/tts")
async def generate_artifact_tts(slug: str, payload: TTSRequest) -> dict:
    with db_session() as conn:
        artifact = _get_published_artifact_or_404(conn, slug)
        try:
            result = await synthesize_artifact_audio(
                conn=conn,
                artifact=artifact,
                region=payload.region,
                force_regenerate=payload.force_regenerate,
            )
            return result
        except TTSSynthesisError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/artifacts/{slug}/listen")
def record_listen_event(slug: str, payload: ListenEvent) -> dict:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with db_session() as conn:
        artifact = _get_published_artifact_or_404(conn, slug)
        conn.execute(
            "INSERT INTO listen_logs (artifact_id, region, provider, created_at) VALUES (?, ?, ?, ?)",
            (artifact["id"], payload.region, payload.provider, now),
        )
        conn.execute(
            "UPDATE artifacts SET view_count = view_count + 1 WHERE id = ?",
            (artifact["id"],),
        )
        updated = conn.execute(
            "SELECT view_count FROM artifacts WHERE id = ?", (artifact["id"],)
        ).fetchone()
        return {"ok": True, "view_count": updated["view_count"]}


@router.get("/artifacts/{slug}/qr")
def get_artifact_qr(
    slug: str,
    request: Request,
    framed: bool = Query(default=False),
    download: bool = Query(default=False),
) -> Response:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM artifacts WHERE slug = ? OR UPPER(code) = UPPER(?) LIMIT 1",
            (slug.strip(), slug.strip()),
        ).fetchone()
        artifact = row_to_artifact(row)
        if not artifact:
            raise HTTPException(status_code=404, detail="Không tìm thấy hiện vật.")

        base_url = resolve_base_url(conn, request)
        target_url = f"{base_url}/artifact/{artifact['slug']}"
        png_bytes = generate_qr_png(
            target_url=target_url,
            framed=framed,
            title=artifact["name"],
            code=artifact["code"],
            ethnic_group=artifact["ethnic_group"],
        )
        headers = {}
        if download:
            suffix = "the-qr" if framed else "qr"
            headers["Content-Disposition"] = f'attachment; filename="{artifact["slug"]}-{suffix}.png"'
        return Response(content=png_bytes, media_type="image/png", headers=headers)
