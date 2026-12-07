"""Điểm khởi chạy Web App Thuyết minh Hiện vật Bảo tàng Văn hóa các dân tộc Việt Nam."""

import uvicorn

from app.config import PORT, detect_lan_ip, get_default_base_url


def main() -> None:
    lan_ip = detect_lan_ip()
    default_url = get_default_base_url()
    print("=" * 72)
    print("  HỆ THỐNG THUYẾT MINH HIỆN VẬT ĐA GIỌNG ĐỌC")
    print("  Bảo tàng Văn hóa các dân tộc Việt Nam - Thái Nguyên")
    print("=" * 72)
    print(f"  • Truy cập trên máy tính : http://127.0.0.1:{PORT}")
    print(f"  • Truy cập qua Wi-Fi/LAN : http://{lan_ip}:{PORT}")
    print(f"  • URL mặc định cho mã QR : {default_url}")
    print(f"  • Trang Quản trị         : http://127.0.0.1:{PORT}/admin")
    print("=" * 72)
    uvicorn.run("app.main:app", host="0.0.0.0", port=PORT, reload=False)


if __name__ == "__main__":
    main()
