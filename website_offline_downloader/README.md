# Tải Website Offline

> Đồ án môn học: xây dựng chương trình tải website tĩnh để lưu trên máy tính và xem ngoại tuyến.

Ứng dụng tải trang bắt đầu, các trang cùng tên miền ở cấp 1 và cấp 2, cùng các tài nguyên HTML tham chiếu như CSS, JavaScript, ảnh, font, biểu tượng và tệp CSS lồng nhau. Các URL trùng được loại theo URL chuẩn hóa; các liên kết trong phạm vi đã tải được đổi sang đường dẫn tương đối trên máy.

## Tính năng

- Giao diện desktop bằng Tkinter và giao diện dòng lệnh.
- Duyệt liên kết theo chiều rộng, tối đa hai cấp trang con.
- Chỉ duyệt trang HTML thuộc cùng tên miền với URL ban đầu; `www.` và tên miền gốc được xem là cùng tên miền.
- Tải tài nguyên được tham chiếu trong HTML/CSS; tải thêm tài nguyên CDN và import module JavaScript nếu máy chủ cho phép.
- Loại URL trùng và bỏ fragment khi nhận diện tài nguyên; vẫn giữ fragment trong liên kết cục bộ.
- Lưu đường dẫn tương đối, xử lý query để tránh ghi đè hai URL khác nhau lên cùng tệp.
- Tạo `START_HERE.html` để mở trang bắt đầu và `crawl_report.json` ghi số liệu, URL tải lỗi.
- Có thể dừng quá trình tải; các tệp đã tải xong vẫn được giữ lại.

## Yêu cầu

- Windows 10/11, macOS hoặc Linux.
- Python 3.10 trở lên.
- Có kết nối Internet khi tải website.

## Cài đặt và chạy giao diện

**Cách nhanh trên Windows:** nhấp đúp `CHAY_NHANH_WINDOWS.bat`. Tệp này tự chuyển vào đúng thư mục dự án, tạo `.venv` tại đây, cài thư viện và mở ứng dụng. Cần có Python 3.10+ và kết nối Internet ở lần cài đầu.

Hoặc mở PowerShell và chạy các lệnh sau (không cần kích hoạt môi trường):

```powershell
Set-Location -LiteralPath 'C:\Users\phamd\OneDrive\Documents\New project\website_offline_downloader'
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Trên macOS/Linux, dùng `python3 -m venv .venv`, `source .venv/bin/activate`, sau đó chạy `python3 main.py`.

Nhập URL trang chủ, chọn thư mục lưu và đặt độ sâu `2`. Nhấn **Bắt đầu tải**. Khi hoàn tất, mở `START_HERE.html` trong thư mục kết quả để xem bản đã lưu.

## Chạy bằng dòng lệnh

```powershell
python main.py https://example.com -o .\ket_qua --max-depth 2
```

Tham số:

| Tham số | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `url` | — | URL bắt đầu; bỏ trống để mở giao diện desktop |
| `-o`, `--output` | `website_offline_output` | Thư mục lưu website |
| `--max-depth` | `2` | Độ sâu liên kết HTML: `0`, `1` hoặc `2` |
| `--max-pages` | `1000` | Giới hạn số trang HTML |
| `--timeout` | `20` giây | Thời gian chờ cho mỗi yêu cầu |

Ví dụ tải trang chủ và các trang cấp 1:

```powershell
python main.py https://example.com -o .\ket_qua_cap_1 --max-depth 1
```

## Cấu trúc thư mục kết quả

```text
ket_qua/
├── START_HERE.html       # lối vào tới trang bắt đầu đã tải
├── crawl_report.json     # tổng kết lượt tải và URL lỗi
├── index.html            # trang chủ nếu URL bắt đầu ở đường dẫn /
├── ...                   # các trang và tài nguyên theo đường dẫn URL
└── assets/external/      # tài nguyên CDN, chia theo tên miền và giao thức
```

## Cách hoạt động

1. Chuẩn hóa URL đầu vào và tạo hàng đợi BFS.
2. Tải trang HTML, phân tích liên kết trang và các URL tài nguyên.
3. Thêm URL trang cùng tên miền vào hàng đợi nếu độ sâu không vượt quá giới hạn; URL đã gặp chỉ được xử lý một lần.
4. Tải tài nguyên. Với CSS, phân tích `url(...)` và `@import`; với JavaScript, xử lý các đường dẫn import tĩnh có dạng tương đối hoặc URL.
5. Ghi HTML và tài nguyên vào cấu trúc thư mục cục bộ, thay liên kết nằm trong phạm vi đã lưu bằng đường dẫn tương đối.
6. Ghi báo cáo JSON và tạo trang `START_HERE.html`.

## Giới hạn cần trình bày

- Đây là trình tải nội dung tĩnh. Trang cần đăng nhập, CAPTCHA, nội dung tạo sau khi chạy JavaScript, API động hoặc thao tác gửi biểu mẫu có thể không hoạt động như website trực tuyến.
- Trang con ở cấp sâu hơn giới hạn và liên kết ngoài vẫn giữ URL trực tuyến; ứng dụng không tải cả website bên ngoài.
- Tệp tài nguyên không tải được sẽ giữ URL gốc trong trang và được ghi trong `crawl_report.json`.
- Các import JavaScript được nhận diện bằng mẫu văn bản phổ biến; ứng dụng không thực thi JavaScript để khám phá URL được ghép động.
- Mặc định có giới hạn 1.000 URL trang để tránh lượt tải ngoài dự kiến; có thể thay đổi bằng `--max-pages`.

## Tệp trong đồ án

- `main.py`: ứng dụng Tkinter, CLI, crawler, xử lý URL và ghi kết quả.
- `requirements.txt`: thư viện Python cần cài.
- `BAO_CAO_DO_AN.md`: báo cáo, thiết kế, thuật toán và kịch bản trình bày.
