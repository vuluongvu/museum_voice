"""Các route trả về trang HTML Jinja2 cho du khách và quản trị viên."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.auth import get_current_admin
from app.config import TEMPLATES_DIR
from app.database import db_session, row_to_artifact
from app.routers.api_public import resolve_base_url

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
router = APIRouter(tags=["pages"])


@router.get("/", response_class=HTMLResponse)
def home_page(request: Request):
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM artifacts WHERE is_published = 1 ORDER BY id ASC"
        ).fetchall()
        artifacts = [row_to_artifact(r) for r in rows]
        galleries = sorted({a["gallery_room"] for a in artifacts})
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "artifacts": artifacts,
            "galleries": galleries,
            "total_artifacts": len(artifacts),
        },
    )


@router.get("/artifact/{slug}", response_class=HTMLResponse)
def artifact_page(request: Request, slug: str):
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT * FROM artifacts
            WHERE (slug = ? OR UPPER(code) = UPPER(?)) AND is_published = 1
            LIMIT 1
            """,
            (slug.strip(), slug.strip()),
        ).fetchone()
        artifact = row_to_artifact(row)
        if not artifact:
            return templates.TemplateResponse(
                request,
                "404.html",
                {"slug": slug},
                status_code=404,
            )

        related_rows = conn.execute(
            """
            SELECT id, code, slug, name, ethnic_group, gallery_room, short_desc, image_url, view_count
            FROM artifacts
            WHERE is_published = 1 AND id != ?
            ORDER BY CASE WHEN gallery_room = ? THEN 0 ELSE 1 END, id ASC
            LIMIT 3
            """,
            (artifact["id"], artifact["gallery_room"]),
        ).fetchall()
        related = [dict(r) for r in related_rows]
        base_url = resolve_base_url(conn, request)

    return templates.TemplateResponse(
        request,
        "artifact.html",
        {
            "artifact": artifact,
            "related": related,
            "share_url": f"{base_url}/artifact/{artifact['slug']}",
        },
    )


@router.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(request: Request):
    if get_current_admin(request):
        return RedirectResponse(url="/admin", status_code=302)
    return templates.TemplateResponse(request, "admin_login.html", {})


@router.get("/admin", response_class=HTMLResponse)
def admin_dashboard_page(request: Request):
    username = get_current_admin(request)
    if not username:
        return RedirectResponse(url="/admin/login", status_code=302)
    return templates.TemplateResponse(
        request,
        "admin.html",
        {"admin_username": username},
    )


@router.get("/admin/qr-print", response_class=HTMLResponse)
def admin_qr_print_page(request: Request):
    username = get_current_admin(request)
    if not username:
        return RedirectResponse(url="/admin/login", status_code=302)
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM artifacts ORDER BY id ASC").fetchall()
        artifacts = [row_to_artifact(r) for r in rows]
        base_url = resolve_base_url(conn, request)
    return templates.TemplateResponse(
        request,
        "qr_print.html",
        {
            "artifacts": artifacts,
            "base_url": base_url,
        },
    )
