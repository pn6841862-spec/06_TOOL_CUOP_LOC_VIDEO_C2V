# C2V CHECK

Web app local (`FastAPI` + `SQLite` + `yt-dlp` + `Pillow dHash`) tương đương giao diện `check.c2vtool.com`:
- **Shadowban**: Đánh giá tín hiệu hiển thị công khai của video/kênh TikTok.
- **Passkey**: Kiểm tra hồ sơ TikTok & hiển thị thẻ trạng thái đăng nhập (Passkey/Email/SĐT/OAuth/Mật khẩu).
- **Video trùng**: Quét video mới nhất của kênh, băm perceptual `dHash` và đối chiếu trùng lặp qua CSDL SQLite cục bộ.
- **Đã check & Lịch sử**: Lưu trữ toàn bộ vân tay video và lịch sử kiểm tra ngay trên máy.

## Chạy
```bat
python app.py
```
Truy cập `http://127.0.0.1:8765`.

