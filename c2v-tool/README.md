# C2V TOOL

Bộ công cụ xử lý video hàng loạt (PySide6 + FFmpeg) với 7 tab đầy đủ:
1. **Chức năng chính**: Cắt/chia part, thêm tiêu đề từ tên file, Custom Text, PART badge, logo watermark, nền solid/blur/image, hiệu ứng, crop, lật, tốc độ, âm lượng, phân loại 9:16/16:9, tự chia folder, lưu/tải cấu hình JSON, xem trước trực tiếp.
2. **C2V GHÉP VIDEO**: Ghép nhiều video theo nhóm N clip, chèn video hook ngẫu nhiên, xáo trộn, đổi tên ngẫu nhiên, lọc theo thời lượng.
3. **FAST CUT**: Cắt nhanh nhiều video theo giây và số đoạn (Mặc định / Giữ-Bỏ xen kẽ / Ngẫu nhiên).
4. **DUET**: Ghép 2 thư mục video song song (Ngang / Trên-Dưới) với thanh chỉnh âm lượng riêng.
5. **AUDIO**: Tách âm thanh hàng loạt, ghép nhạc vào video theo thứ tự hoặc ngẫu nhiên, chỉnh tốc độ & âm lượng.
6. **CẮT CHUYỂN CẢNH**: Tự động phát hiện chuyển cảnh (FFmpeg `scdet`) và cắt thành từng clip.
7. **GHÉP VIDEO VER OLD**: Hiển thị danh sách kèm thumbnail, tick chọn, tính tổng thời lượng, random ghép.

## Chạy
```bat
python main.py
```
hoặc mở `run.bat`.

