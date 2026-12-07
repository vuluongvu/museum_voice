"""Bộ kiểm thử cho Web App Thuyết minh Hiện vật Đa giọng đọc (Viettel AI TTS)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, database
from app.main import app
from app.services.tts import TTSSynthesisError, ViettelAITTSProvider


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Cô lập SQLite DB, thư mục audio_cache và uploads cho mỗi lần chạy test."""
    db_file = tmp_path / "test_museum.db"
    static_dir = tmp_path / "static"
    (static_dir / "audio_cache").mkdir(parents=True, exist_ok=True)
    (static_dir / "uploads").mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr(database, "DB_PATH", db_file)
    monkeypatch.setattr(config, "AUDIO_CACHE_DIR", static_dir / "audio_cache")
    monkeypatch.setattr(config, "UPLOADS_DIR", static_dir / "uploads")
    monkeypatch.setattr(config, "STATIC_DIR", static_dir)
    monkeypatch.setattr(config, "ENV_VIETTEL_API_TOKEN", "")
    monkeypatch.setattr(database, "ENV_VIETTEL_API_TOKEN", "")

    from app.routers import api_admin
    from app.services import tts as tts_service

    monkeypatch.setattr(tts_service, "AUDIO_CACHE_DIR", static_dir / "audio_cache")
    monkeypatch.setattr(tts_service, "STATIC_DIR", static_dir)
    monkeypatch.setattr(api_admin, "AUDIO_CACHE_DIR", static_dir / "audio_cache")
    monkeypatch.setattr(api_admin, "UPLOADS_DIR", static_dir / "uploads")
    monkeypatch.setattr(api_admin, "STATIC_DIR", static_dir)

    database.init_db()
    with TestClient(app) as client:
        yield client, static_dir


def test_seed_data_and_public_pages(isolated_env):
    client, _ = isolated_env

    res_list = client.get("/api/artifacts")
    assert res_list.status_code == 200
    data = res_list.json()
    assert data["total"] == 8

    res_home = client.get("/")
    assert res_home.status_code == 200
    assert "Bảo tàng Văn hóa các dân tộc Việt Nam" in res_home.text
    assert "Đàn Tính (Tính tẩu) của dân tộc Tày" in res_home.text

    res_detail = client.get("/artifact/dan-tinh-tay")
    assert res_detail.status_code == 200
    assert "Miền Bắc" in res_detail.text
    assert "Miền Trung" in res_detail.text
    assert "Miền Nam" in res_detail.text
    assert "Giọng Nam" not in res_detail.text
    assert 'id="genderToggle"' not in res_detail.text

    res_by_code = client.get("/artifact/BT-TT-001")
    assert res_by_code.status_code == 200
    assert "Đàn Tính" in res_by_code.text

    assert client.get("/artifact/khong-ton-tai-xyz").status_code == 404

    res_login = client.get("/admin/login")
    assert res_login.status_code == 200
    assert "Đăng nhập hệ thống" in res_login.text


def test_qr_code_generation_raw_and_framed(isolated_env):
    client, _ = isolated_env

    res_raw = client.get("/api/artifacts/dan-tinh-tay/qr")
    assert res_raw.status_code == 200
    assert res_raw.headers["content-type"] == "image/png"
    assert res_raw.content[:8] == b"\x89PNG\r\n\x1a\n"

    res_framed = client.get("/api/artifacts/dan-tinh-tay/qr?framed=1&download=1")
    assert res_framed.status_code == 200
    assert res_framed.headers["content-type"] == "image/png"
    assert "attachment;" in res_framed.headers.get("content-disposition", "")
    assert res_framed.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(res_framed.content) > len(res_raw.content)


def test_viettel_tts_missing_token_returns_503(isolated_env):
    """Chưa cấu hình Viettel AI Token phải trả về HTTP 503 kèm hướng dẫn rõ ràng."""
    client, _ = isolated_env

    res = client.post(
        "/api/artifacts/dan-tinh-tay/tts",
        json={"region": "north"},
    )
    assert res.status_code == 503
    assert "Viettel AI Token" in res.json()["detail"]


def test_viettel_provider_http_contract_and_error_handling():
    """Unit test kiểm tra request gửi tới Viettel AI (giọng nữ tự nhiên speed=0.95) và xử lý lỗi JSON."""
    fake_mp3 = b"ID3" + b"\x00" * 512
    seen_calls: list[tuple[str, str, float, str, int]] = []

    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://viettelai.vn/tts/speech_synthesis"
        body = json.loads(request.content.decode("utf-8"))
        seen_calls.append((body["token"], body["voice"], body["speed"], body["text"], body["tts_return_option"]))
        return httpx.Response(200, content=fake_mp3, headers={"content-type": "audio/mpeg"})

    provider = ViettelAITTSProvider("vt-demo-token", transport=httpx.MockTransport(ok_handler))
    expected_voices = [
        ("north", None, "hn-thaochi"),
        ("central", None, "hue-maingoc"),
        ("south", None, "hcm-thuydung"),
        ("south", "hcm-thuyduyen", "hcm-thuyduyen"),
    ]
    for region, custom_voice_id, voice_code in expected_voices:
        audio_bytes, preset = asyncio.run(provider.synthesize_bytes("Xin chào", region, voice_id=custom_voice_id))
        assert audio_bytes == fake_mp3
        assert preset.voice_id == voice_code

    assert len(seen_calls) == 4
    assert all(call[0] == "vt-demo-token" and call[2] == 0.95 and call[4] == 3 for call in seen_calls)

    # Kiểm tra trường hợp Viettel trả lỗi dạng JSON kèm HTTP 200
    def json_err_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": -1, "message": "Invalid token"},
            headers={"content-type": "application/json"},
        )

    bad_provider = ViettelAITTSProvider("bad-token", transport=httpx.MockTransport(json_err_handler))
    with pytest.raises(TTSSynthesisError, match="Invalid token"):
        asyncio.run(bad_provider.synthesize_bytes("Xin chào", "north"))


def test_viettel_tts_3_regions_cache_and_pregenerate(isolated_env, monkeypatch: pytest.MonkeyPatch):
    """Kiểm tra tổng hợp 3 miền giọng nữ tự nhiên, cache MP3, pregenerate và đổi giọng nữ trong Admin."""
    client, static_dir = isolated_env

    async def fake_viettel_bytes(self, text: str, region: str, voice_id=None):
        assert self.token == "vt-test-token"
        preset = self.get_voice_preset(region, voice_id=voice_id)
        fake_data = f"VIETTEL-{region}-{preset.voice_id}-".encode("utf-8") + b"\x00" * 1500
        return fake_data, preset

    monkeypatch.setattr(ViettelAITTSProvider, "synthesize_bytes", fake_viettel_bytes)

    assert client.post("/api/admin/login", json={"username": "admin", "password": "baotang2026"}).status_code == 200
    assert client.put("/api/admin/settings", json={"viettel_api_token": "vt-test-token"}).status_code == 200

    pregen = client.post("/api/admin/artifacts/1/pregenerate")
    assert pregen.status_code == 200, pregen.text
    results = pregen.json()["results"]
    assert set(results.keys()) == {"north", "central", "south"}

    expected_default_voices = {
        "north": "hn-thaochi",
        "central": "hue-maingoc",
        "south": "hcm-thuydung",
    }
    urls = set()
    for region in ("north", "central", "south"):
        expected_vid = expected_default_voices[region]
        assert results[region]["provider"] == "viettel_ai"
        assert results[region]["voice_id"] == expected_vid
        assert results[region]["cached"] is False
        urls.add(results[region]["audio_url"])
        mp3_file = static_dir / results[region]["audio_url"].replace("/static/", "")
        assert mp3_file.exists()
        assert mp3_file.read_bytes().startswith(f"VIETTEL-{region}-{expected_vid}-".encode("utf-8"))

        cached_res = client.post(
            "/api/artifacts/dan-tinh-tay/tts",
            json={"region": region},
        )
        assert cached_res.status_code == 200
        assert cached_res.json()["cached"] is True
        assert cached_res.json()["voice_id"] == expected_vid
        assert cached_res.json()["audio_url"] == results[region]["audio_url"]

    assert len(urls) == 3

    # Đổi giọng nữ Miền Bắc trong Admin sang Phương Trang -> lần phát tiếp theo phải tạo file mới
    assert client.put("/api/admin/settings", json={"voice_north": "hn-phuongtrang"}).status_code == 200
    switched_res = client.post("/api/artifacts/dan-tinh-tay/tts", json={"region": "north"})
    assert switched_res.status_code == 200
    assert switched_res.json()["cached"] is False
    assert switched_res.json()["voice_id"] == "hn-phuongtrang"
    assert "hn-phuongtrang" in switched_res.json()["audio_url"]


def test_admin_auth_crud_upload_listen_and_settings(isolated_env):
    client, _ = isolated_env

    assert client.get("/api/admin/stats").status_code == 401
    assert client.get("/admin", follow_redirects=False).status_code == 302

    assert client.post("/api/admin/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    assert client.post("/api/admin/login", json={"username": "admin", "password": "baotang2026"}).status_code == 200

    create_res = client.post(
        "/api/admin/artifacts",
        json={
            "code": "BT-TEST-01",
            "name": "Cồng chiêng thử nghiệm",
            "ethnic_group": "Dân tộc Ê Đê",
            "gallery_room": "Phòng 5 – Nhóm ngôn ngữ Nam Đảo",
            "short_desc": "Mô tả ngắn hiện vật thử nghiệm kiểm tra CRUD.",
            "narration_text": "Đây là lời thuyết minh thử nghiệm cho hiện vật Cồng chiêng dân tộc Ê Đê.",
            "highlights": ["Điểm nổi bật 1", "Điểm nổi bật 2"],
            "is_published": True,
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()["artifact"]
    art_id = created["id"]
    art_slug = created["slug"]

    upd_res = client.put(f"/api/admin/artifacts/{art_id}", json={"era": "Đầu thế kỷ XX"})
    assert upd_res.status_code == 200
    assert upd_res.json()["artifact"]["era"] == "Đầu thế kỷ XX"

    img_res = client.post(
        "/api/admin/upload-image",
        files={"file": ("sample.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "image/svg+xml")},
    )
    assert img_res.status_code == 200
    assert img_res.json()["image_url"].startswith("/static/uploads/")

    # Upload file thu âm thủ công cho Miền Trung -> ưu tiên phát kể cả khi chưa có Viettel token
    aud_res = client.post(
        f"/api/admin/artifacts/{art_id}/upload-audio",
        data={"region": "central"},
        files={"file": ("hue.mp3", b"ID3" + b"\x00" * 300, "audio/mpeg")},
    )
    assert aud_res.status_code == 200

    tts_custom_res = client.post(
        f"/api/artifacts/{art_slug}/tts",
        json={"region": "central"},
    )
    assert tts_custom_res.status_code == 200
    assert tts_custom_res.json()["is_custom"] is True
    assert tts_custom_res.json()["provider"] == "custom"

    assert client.post(f"/api/artifacts/{art_slug}/listen", json={"region": "north"}).status_code == 200
    assert client.post(f"/api/artifacts/{art_slug}/listen", json={"region": "south"}).status_code == 200

    stats = client.get("/api/admin/stats").json()
    assert stats["total_artifacts"] == 9
    assert stats["region_counts"]["north"] >= 1
    assert stats["region_counts"]["south"] >= 1

    # Từ chối mã giọng nam khi cập nhật cài đặt
    bad_set_res = client.put("/api/admin/settings", json={"voice_north": "hn-tienquan"})
    assert bad_set_res.status_code == 400

    set_res = client.put(
        "/api/admin/settings",
        json={
            "base_url": "http://192.168.1.50:8000",
            "voice_north": "hn-thaochi",
            "voice_south": "hcm-thuyduyen",
            "viettel_api_token": "vt-key-123456",
        },
    )
    assert set_res.status_code == 200
    get_set = client.get("/api/admin/settings").json()
    assert get_set["base_url"] == "http://192.168.1.50:8000"
    assert get_set["voice_north"] == "hn-thaochi"
    assert get_set["voice_south"] == "hcm-thuyduyen"
    assert get_set["has_viettel_api_token"] is True
    assert "female_voice_options" in get_set

    assert client.delete(f"/api/admin/artifacts/{art_id}").status_code == 200
    assert client.get(f"/api/artifacts/{art_slug}").status_code == 404
