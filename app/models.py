"""Các Pydantic schema dùng cho xác thực dữ liệu đầu vào/đầu ra của API."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

RegionType = Literal["north", "central", "south"]


class ArtifactBase(BaseModel):
    code: str = Field(..., min_length=2, max_length=40, description="Mã kiểm kê hiện vật")
    slug: Optional[str] = Field(default=None, max_length=120)
    name: str = Field(..., min_length=2, max_length=200)
    ethnic_group: str = Field(..., min_length=1, max_length=120)
    language_family: str = Field(default="", max_length=120)
    gallery_room: str = Field(..., min_length=1, max_length=160)
    era: str = Field(default="", max_length=120)
    material: str = Field(default="", max_length=200)
    origin: str = Field(default="", max_length=200)
    dimensions: str = Field(default="", max_length=160)
    short_desc: str = Field(..., min_length=5, max_length=600)
    narration_text: str = Field(..., min_length=10, max_length=8000)
    highlights: list[str] = Field(default_factory=list)
    image_url: str = Field(default="/static/images/artifacts/default.svg", max_length=500)
    is_published: bool = True


class ArtifactCreate(ArtifactBase):
    pass


class ArtifactUpdate(BaseModel):
    code: Optional[str] = Field(default=None, min_length=2, max_length=40)
    slug: Optional[str] = Field(default=None, max_length=120)
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    ethnic_group: Optional[str] = Field(default=None, min_length=1, max_length=120)
    language_family: Optional[str] = Field(default=None, max_length=120)
    gallery_room: Optional[str] = Field(default=None, min_length=1, max_length=160)
    era: Optional[str] = Field(default=None, max_length=120)
    material: Optional[str] = Field(default=None, max_length=200)
    origin: Optional[str] = Field(default=None, max_length=200)
    dimensions: Optional[str] = Field(default=None, max_length=160)
    short_desc: Optional[str] = Field(default=None, min_length=5, max_length=600)
    narration_text: Optional[str] = Field(default=None, min_length=10, max_length=8000)
    highlights: Optional[list[str]] = None
    image_url: Optional[str] = Field(default=None, max_length=500)
    is_published: Optional[bool] = None


class TTSRequest(BaseModel):
    region: RegionType = "north"
    force_regenerate: bool = False


class TTSTestRequest(BaseModel):
    region: RegionType = "north"
    voice_id: Optional[str] = Field(default=None, max_length=60)
    text: str = Field(
        default="Chào mừng quý khách đến tham quan Bảo tàng Văn hóa các dân tộc Việt Nam tại Thái Nguyên.",
        min_length=5,
        max_length=500,
    )


class ListenEvent(BaseModel):
    region: RegionType = "north"
    provider: str = Field(default="viettel_ai", max_length=40)


class SettingsUpdate(BaseModel):
    base_url: Optional[str] = Field(default=None, max_length=300)
    voice_north: Optional[str] = Field(default=None, max_length=60)
    voice_central: Optional[str] = Field(default=None, max_length=60)
    voice_south: Optional[str] = Field(default=None, max_length=60)
    viettel_api_token: Optional[str] = Field(default=None, max_length=300)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=1, max_length=120)
