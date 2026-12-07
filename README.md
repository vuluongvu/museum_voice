# Hệ thống Thuyết minh Hiện vật Đa giọng đọc
**Bảo tàng Văn hóa các dân tộc Việt Nam – TP. Thái Nguyên**  
*Tác giả thực hiện: Lương Văn Vũ*

Ứng dụng Web App thuyết minh tự động đa vùng miền (**Bắc – Trung – Nam**) qua mã QR và API **Viettel AI Text-to-Speech**, giúp du khách quét mã QR tại tủ trưng bày và nghe thuyết minh ngay trên trình duyệt điện thoại hoặc máy tính mà không cần cài đặt ứng dụng.

---

## 1. Tính năng nổi bật

- **Cổng tham quan cho du khách (`/`, `/artifact/{slug}`)**:
  - Tìm kiếm hiện vật theo tên, mã kiểm kê (`BT-TT-001`), dân tộc, lọc theo 5 phòng trưng bày của Bảo tàng Văn hóa các dân tộc Việt Nam.
  - Quét mã QR trực tiếp bằng camera trình duyệt (`html5-qrcode`) hoặc nhập mã hiện vật nhanh.
  - Lựa chọn **3 giọng nữ tự nhiên vùng miền chuẩn bản địa (Viettel AI TTS, tốc độ đọc truyền cảm 0.95x)**:
    - **Miền Bắc (Hà Nội)**: `hn-thaochi` (*Thảo Chi · mặc định*), cùng các lựa chọn `hn-phuongtrang`, `hn-quynhanh`, `hn-thanhha`, `hn-thanhphuong` trong `/admin`
    - **Miền Trung (Huế)**: `hue-maingoc` (*Mai Ngọc*)
    - **Miền Nam (TP.HCM)**: `hcm-thuydung` (*Thùy Dung · mặc định*), cùng các lựa chọn `hcm-thuyduyen`, `hcm-diemmy`, `hcm-phuongly`, `hn-leyen` trong `/admin`
  - Trình phát âm thanh tùy chỉnh (Play/Pause, tua ±10s, tốc độ `0.85x – 1.25x`), điều chỉnh cỡ chữ cho người lớn tuổi, và dự phòng Web Speech API trình duyệt nếu mất kết nối.
- **Bộ nhớ đệm MP3 thông minh (`app/services/tts.py`)**:
  - Lưu sẵn file `.mp3` theo hàm băm văn bản trong `static/audio_cache/` sau lần tổng hợp đầu tiên, giúp các lượt quét QR tiếp theo phát tức thì và tiết kiệm hạn mức API Viettel AI.
  - Hỗ trợ tải lên file ghi âm thật của bảo tàng cho từng vùng miền (ưu tiên phát trước TTS).
- **Cổng Quản trị & In ấn mã QR (`/admin`, `/admin/qr-print`)**:
  - Thống kê lượt nghe, tỷ lệ chọn giọng Bắc/Trung/Nam, Top 5 hiện vật nghe nhiều nhất.
  - Thêm/Sửa/Xóa hiện vật, tải ảnh lên, tạo sẵn đồng loạt 3 file âm thanh Bắc – Trung – Nam.
  - Sinh mã QR PNG chất lượng cao (có khung nhãn trưng bày và trang in A4 hàng loạt).

---

## 2. Cài đặt và Khởi chạy

```powershell
# 1. Tạo và kích hoạt môi trường ảo (nếu chưa có)
uv venv .venv --python 3.13
.venv\Scripts\activate

# 2. Cài đặt thư viện phụ thuộc
uv pip install -r requirements.txt

# 3. (Tùy chọn) Tạo file .env từ mẫu để cấu hình sẵn Token hoặc đổi mật khẩu Admin
copy .env.example .env

# 4. Khởi chạy Web App
python run.py
```

Sau khi chạy `python run.py`, mở trình duyệt tại:
- Trang du khách: `http://127.0.0.1:8000`
- Trang quản trị: `http://127.0.0.1:8000/admin` (Tài khoản mặc định: `admin` / `baotang2026`)

---

## 3. Cấu hình Viettel AI Token

1. Đăng ký/đăng nhập tài khoản tại https://viettelai.vn và lấy Token tại https://viettelai.vn/dashboard/token.
2. Vào `http://127.0.0.1:8000/admin` → tab **Cài đặt Viettel AI & Hệ thống** → dán Token và bấm **Lưu cấu hình** (hoặc điền `VIETTEL_API_TOKEN` vào `.env`).
3. Bấm **Nghe thử Miền Bắc / Miền Trung / Miền Nam** để kiểm tra ngay.

---

## 4. Chạy kiểm thử tự động

```powershell
.venv\Scripts\python.exe -m pytest -v
```
