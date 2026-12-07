"""Dịch vụ tạo mã QR PNG (thường hoặc có khung nhãn in ấn) cho từng hiện vật."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Optional

import qrcode
from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Tìm font hệ thống hỗ trợ tiếng Việt trên Windows/Linux, fallback về font mặc định."""
    candidates = (
        [
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/seguisb.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if bbox[2] - bbox[0] <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines[:3]


def generate_qr_png(
    target_url: str,
    framed: bool = False,
    title: Optional[str] = None,
    code: Optional[str] = None,
    ethnic_group: Optional[str] = None,
) -> bytes:
    """Sinh ảnh PNG mã QR trỏ đến trang thuyết minh của hiện vật."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=2,
    )
    qr.add_data(target_url)
    qr.make(fit=True)

    qr_img = qr.make_image(fill_color="#1C1E21", back_color="#FFFFFF").convert("RGB")

    if not framed:
        buf = io.BytesIO()
        qr_img.resize((420, 420), Image.Resampling.NEAREST).save(buf, format="PNG")
        return buf.getvalue()

    # Khung thẻ QR chuẩn trưng bày tại Bảo tàng (560 x 720 px)
    width, height = 560, 720
    card = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(card)

    # Viền khung xanh dương cổ điển
    draw.rectangle([16, 16, width - 16, height - 16], outline="#3B5998", width=3)
    draw.rectangle([24, 24, width - 24, height - 24], outline="#D8DFEA", width=1)

    # Thanh tiêu đề xanh dương #3B5998 phía trên
    draw.rectangle([16, 16, width - 16, 102], fill="#3B5998")

    font_header = _load_font(17, bold=True)
    font_sub = _load_font(13, bold=False)
    font_title = _load_font(22, bold=True)
    font_meta = _load_font(15, bold=False)
    font_cta = _load_font(15, bold=True)

    draw.text(
        (width // 2, 46),
        "BẢO TÀNG VĂN HÓA CÁC DÂN TỘC VIỆT NAM",
        fill="#FFFFFF",
        font=font_header,
        anchor="mm",
    )
    draw.text(
        (width // 2, 74),
        "THÁI NGUYÊN · THUYẾT MINH ĐA GIỌNG ĐỌC",
        fill="#D8DFEA",
        font=font_sub,
        anchor="mm",
    )

    # Nền trắng chứa mã QR ở giữa
    qr_box_size = 330
    qr_resized = qr_img.resize((qr_box_size, qr_box_size), Image.Resampling.NEAREST)
    qr_x = (width - qr_box_size) // 2
    qr_y = 132
    draw.rectangle(
        [qr_x - 18, qr_y - 18, qr_x + qr_box_size + 18, qr_y + qr_box_size + 18],
        fill="#FFFFFF",
        outline="#BDC7D8",
        width=2,
    )
    card.paste(qr_resized, (qr_x, qr_y))

    # Tên hiện vật và mã kiểm kê
    text_y = qr_y + qr_box_size + 42
    if code or ethnic_group:
        badge_text = " · ".join(part for part in (code, ethnic_group) if part)
        draw.text((width // 2, text_y), badge_text, fill="#3B5998", font=font_meta, anchor="mm")
        text_y += 28

    if title:
        lines = _wrap_text(draw, title, font_title, width - 80)
        for line in lines:
            draw.text((width // 2, text_y), line, fill="#1C1E21", font=font_title, anchor="mm")
            text_y += 28

    # Hướng dẫn quét mã ở đáy thẻ
    draw.rectangle([54, height - 84, width - 54, height - 38], fill="#2D4373")
    draw.text(
        (width // 2, height - 61),
        "Quét QR để nghe thuyết minh Bắc · Trung · Nam",
        fill="#FFFFFF",
        font=font_cta,
        anchor="mm",
    )

    buf = io.BytesIO()
    card.save(buf, format="PNG")
    return buf.getvalue()
