# Ma-nguon-HTML

## Đồ án: Tải website tĩnh để xem offline

Chương trình tải trang chủ và các trang cùng tên miền đến cấp 2, lưu HTML/CSS/JavaScript/hình ảnh và tài nguyên liên quan, loại URL trùng, rồi đổi liên kết đã tải sang đường dẫn cục bộ.

- **Mã nguồn và hướng dẫn:** [website_offline_downloader/README.md](website_offline_downloader/README.md)
- **Báo cáo đồ án:** [website_offline_downloader/BAO_CAO_DO_AN.md](website_offline_downloader/BAO_CAO_DO_AN.md)
- **Chạy nhanh trên Windows:** nhấp đúp `website_offline_downloader/CHAY_NHANH_WINDOWS.bat`.

### Chạy thủ công trên Windows

```powershell
cd website_offline_downloader
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Yêu cầu Python 3.10 trở lên. Sau khi mở ứng dụng, nhập URL, chọn thư mục lưu và đặt độ sâu tối đa 2. Kết quả tải gồm `START_HERE.html` và `crawl_report.json`.
