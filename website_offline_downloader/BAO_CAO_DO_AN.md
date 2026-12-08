# BÁO CÁO ĐỒ ÁN

## XÂY DỰNG CHƯƠNG TRÌNH TẢI WEBSITE TĨNH ĐỂ XEM NGOẠI TUYẾN

**Sinh viên:** ........................................................<br>
**Mã số sinh viên:** .................................................<br>
**Lớp:** .............................................................<br>
**Giảng viên hướng dẫn:** ............................................<br>
**Môn học:** .........................................................<br>
**Năm học:** .........................................................

> Trước khi nộp, điền các thông tin cá nhân/môn học và chạy phần mềm với website được giảng viên cho phép để bổ sung ảnh minh họa, kết quả thực nghiệm.

## Tóm tắt

Đồ án xây dựng chương trình tải một website tĩnh về máy tính. Từ URL trang chủ do người dùng nhập, chương trình thu thập các trang HTML cùng tên miền ở độ sâu tối đa hai cấp, tải các tài nguyên được tham chiếu như CSS, JavaScript, hình ảnh, font và một số tệp đa phương tiện. URL trùng được nhận diện bằng URL chuẩn hóa. Các liên kết thuộc phạm vi đã tải được chuyển thành đường dẫn tương đối để người dùng mở trang lưu bằng trình duyệt khi không có kết nối Internet.

Chương trình được viết bằng Python. Giao diện desktop sử dụng Tkinter; thư viện Requests thực hiện HTTP; Beautiful Soup phân tích HTML. Kết quả gồm các tệp website, trang mở nhanh `START_HERE.html` và báo cáo `crawl_report.json`.

**Từ khóa:** web crawler, website tĩnh, BFS, URL, HTML, CSS, xem ngoại tuyến.

## 1. Đặt vấn đề

Website thường gồm nhiều tài liệu HTML và tài nguyên rời. Lưu riêng trang chủ bằng chức năng “Save page” của trình duyệt không bảo đảm các trang con, ảnh, biểu định kiểu và tập lệnh được lưu đồng bộ. Khi URL vẫn trỏ tới máy chủ từ xa, bản sao cũng không thể hiển thị đầy đủ nếu mất kết nối.

Đề tài giải quyết bài toán thu thập có giới hạn: bắt đầu từ trang chủ, theo các liên kết cùng tên miền tới cấp 1 và cấp 2, tải các tài nguyên liên quan, loại URL trùng và chuyển các tham chiếu đã lưu sang tệp cục bộ.

## 2. Mục tiêu và phạm vi

### 2.1. Mục tiêu

1. Nhập URL trang chủ và chọn thư mục kết quả.
2. Duyệt trang HTML cùng tên miền với độ sâu tối đa hai cấp.
3. Tải CSS, JavaScript, hình ảnh và tài nguyên web được khai báo trong HTML/CSS.
4. Khử trùng lặp URL, tránh lưu đè URL có query khác nhau.
5. Viết lại liên kết nội bộ đã tải thành đường dẫn tương đối cục bộ.
6. Hiển thị trạng thái và ghi báo cáo kết quả.

### 2.2. Phạm vi

Chương trình hướng tới website tĩnh có thể truy cập công khai qua HTTP/HTTPS. Phạm vi thu thập trang HTML do người dùng chọn `max-depth` từ 0 đến 2. Giá trị 2 tương ứng trang bắt đầu (cấp 0), trang liên kết trực tiếp (cấp 1) và trang liên kết từ cấp 1 (cấp 2). Tài nguyên CDN ngoài tên miền được tải nếu được trang tham chiếu và máy chủ cho phép, nhưng HTML ở tên miền ngoài không được thu thập.

Chương trình không đăng nhập, không vượt CAPTCHA, không thực thi JavaScript trong trình duyệt và không bảo đảm các biểu mẫu hoặc chức năng phụ thuộc máy chủ chạy khi ngoại tuyến.

## 3. Phân tích yêu cầu

### 3.1. Tác nhân và đầu vào/đầu ra

- **Tác nhân:** người dùng.
- **Đầu vào:** URL HTTP/HTTPS, thư mục lưu, độ sâu tối đa (0–2), giới hạn trang và timeout.
- **Đầu ra:** cây thư mục HTML/tài nguyên, `START_HERE.html`, `crawl_report.json`.

### 3.2. Yêu cầu chức năng

| Mã | Yêu cầu |
| --- | --- |
| F01 | Chấp nhận URL đầy đủ; tự bổ sung `https://` nếu người dùng chỉ nhập tên miền. |
| F02 | Tải trang bắt đầu và các trang HTML cùng tên miền đến độ sâu được chọn. |
| F03 | Bỏ qua URL đã xử lý; loại fragment khi nhận diện một tài nguyên. |
| F04 | Tải tài nguyên được tham chiếu trong HTML, CSS và module JavaScript phổ biến. |
| F05 | Chuyển liên kết trang và tài nguyên đã tải sang đường dẫn tương đối cục bộ. |
| F06 | Hiển thị tiến trình, cho phép yêu cầu dừng và lưu báo cáo. |
| F07 | Cung cấp giao diện desktop và CLI. |

### 3.3. Yêu cầu phi chức năng

- Có thể cài và chạy trên Windows, macOS, Linux với Python 3.10+.
- Không yêu cầu cơ sở dữ liệu; thông tin kết quả lưu trong hệ thống tệp.
- Có timeout và thử lại một số yêu cầu HTTP lỗi tạm thời.
- Có giới hạn mặc định 1.000 trang để kiểm soát số URL được xử lý.
- Các tên đường dẫn được làm sạch để tránh ký tự không hợp lệ và thoát khỏi thư mục kết quả.

## 4. Cơ sở lý thuyết

### 4.1. Web crawler

Web crawler bắt đầu từ một hoặc nhiều URL gốc, tải tài liệu, trích xuất liên kết và quyết định URL nào được thêm vào hàng đợi tiếp theo. Đồ án dùng **Breadth-First Search (BFS)**: xử lý các trang theo từng lớp khoảng cách từ trang gốc. Vì vậy có thể giới hạn số cấp liên kết rõ ràng.

### 4.2. URL chuẩn hóa và khử trùng lặp

Một liên kết có thể được biểu diễn bằng URL tuyệt đối hoặc tương đối. `urljoin` biến liên kết tương đối thành URL tuyệt đối dựa trên URL trang hiện tại. Khi tạo khóa so sánh, chương trình viết thường scheme/hostname, bỏ `www.` để coi tên miền gốc và biến thể `www` là cùng site, loại fragment (`#...`) và giữ nguyên query. Query được giữ vì các URL như `?id=1` và `?id=2` có thể trả về nội dung khác.

### 4.3. Chuyển URL trực tuyến sang đường dẫn tương đối

Sau khi mỗi URL được ánh xạ tới một tệp trong thư mục đích, chương trình lấy đường dẫn tương đối từ thư mục chứa trang nguồn đến tệp đích. Trình duyệt có thể mở các đường dẫn này qua `file://` mà không cần máy chủ web, với điều kiện chính sách bảo mật của trình duyệt cho phép loại tài nguyên liên quan.

## 5. Thiết kế hệ thống

### 5.1. Kiến trúc

```mermaid
flowchart LR
    U[Người dùng] --> GUI[Giao diện Tkinter]
    U --> CLI[CLI / argparse]
    GUI --> C[Crawler BFS]
    CLI --> C
    C --> N[Requests / HTTP]
    C --> P[Beautiful Soup / HTML]
    C --> R[Viết lại URL và ánh xạ tệp]
    N --> W[Website trên Internet]
    R --> FS[Thư mục website offline]
    R --> J[crawl_report.json]
    FS --> S[START_HERE.html]
```

### 5.2. Luồng xử lý

```mermaid
flowchart TD
    A[Nhập URL và cấu hình] --> B[Chuẩn hóa URL]
    B --> C[Đưa URL gốc vào hàng đợi BFS]
    C --> D{Hàng đợi còn URL?}
    D -- Không --> I[Ghi báo cáo và trang mở đầu]
    D -- Có --> E[Tải trang HTML]
    E --> F[Phân tích liên kết và tài nguyên]
    F --> G[Tải tài nguyên, sửa CSS/JS]
    G --> H[Ghi HTML với liên kết cục bộ]
    H --> K{Còn trong giới hạn độ sâu?}
    K -- Có --> L[Thêm URL cùng site chưa gặp]
    K -- Không --> D
    L --> D
    I --> M[Người dùng mở START_HERE.html]
```

### 5.3. Cấu trúc dữ liệu chính

- `deque[(url, depth)]`: hàng đợi BFS.
- `page_seen: set[str]`: khóa URL trang đã được đưa vào hàng đợi.
- `asset_seen: set[str]`: khóa tài nguyên đã được yêu cầu tải.
- `page_paths: dict[str, str]`: URL trang sang đường dẫn tệp cục bộ.
- `asset_paths: dict[str, str]`: URL tài nguyên sang đường dẫn tệp cục bộ.
- `CrawlReport`: thông tin lượt tải, số trang, số tài nguyên, URL lỗi và trạng thái dừng.

## 6. Thuật toán

### 6.1. Duyệt các trang

```text
chuẩn hóa URL gốc
đưa (URL gốc, cấp 0) vào hàng đợi; đánh dấu URL đã gặp
trong khi hàng đợi không rỗng:
    lấy (URL, cấp) đầu hàng
    tải HTML và xác định đường dẫn lưu
    phân tích các URL trong HTML
    tải và viết lại tài nguyên CSS/JS/ảnh
    đổi liên kết HTML trong phạm vi sang đường dẫn cục bộ
    lưu HTML UTF-8
    nếu cấp < độ sâu tối đa:
        với mỗi liên kết trang cùng tên miền:
            nếu URL chưa gặp và chưa chạm giới hạn trang:
                đánh dấu và thêm (URL, cấp + 1) vào hàng đợi
ghi START_HERE.html và crawl_report.json
```

### 6.2. Tải và viết lại tài nguyên

Tài nguyên được định danh bằng URL chuẩn hóa, sau đó ánh xạ vào một đường dẫn có cấu trúc theo URL. Tài nguyên tên miền ngoài được đặt trong `assets/external/<host>/`. Tài nguyên có query nhận hậu tố băm ngắn để tránh xung đột tên tệp. CSS được phân tích cho `url(...)` và `@import`; các URL tải được chuyển sang đường dẫn tương đối so với tệp CSS. Với JavaScript, chương trình nhận diện import/export module phổ biến có đường dẫn tương đối hoặc URL đầy đủ.

## 7. Cài đặt và sử dụng

### 7.1. Thư viện

- Python 3.10+
- Requests: gửi yêu cầu HTTP, xử lý redirect và retry.
- Beautiful Soup 4: phân tích và ghi lại cấu trúc HTML.
- Tkinter: giao diện desktop (thường đi kèm bản Python trên Windows).

### 7.2. Cài đặt

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 7.3. Khởi chạy

```powershell
python main.py
```

Hoặc chạy CLI:

```powershell
python main.py https://example.com -o .\ket_qua --max-depth 2
```

Sau khi tải xong, mở `ket_qua/START_HERE.html`. Tệp `crawl_report.json` cung cấp số trang, số tài nguyên, thời gian bắt đầu/kết thúc, URL lỗi và trạng thái hủy.

## 8. Kịch bản kiểm thử và minh họa khi bảo vệ

Các bước sau là **kịch bản để sinh viên tự chạy và ghi nhận kết quả**; báo cáo này không khẳng định các lượt chạy đã được thực hiện.

| STT | Thao tác | Kết quả mong đợi |
| --- | --- | --- |
| 1 | Để trống URL rồi bấm tải | Giao diện báo cần nhập địa chỉ. |
| 2 | Nhập `https://example.com`, độ sâu 0 | Tải trang gốc; không duyệt trang HTML con. |
| 3 | Tải site mẫu với độ sâu 2 | Báo cáo ghi nhận các trang tìm thấy đến cấp 2. |
| 4 | Quan sát thư mục đầu ra | Có HTML, CSS, JavaScript/ảnh được máy chủ cung cấp, `START_HERE.html`, báo cáo JSON. |
| 5 | Ngắt mạng rồi mở trang đã tải | Nội dung và tài nguyên đã tải vẫn hiển thị ở mức trình duyệt hỗ trợ. |
| 6 | Tạo nhiều liên kết trỏ cùng URL có fragment khác nhau | Không tải lặp cùng một trang/tài nguyên chỉ vì fragment. |
| 7 | Tham chiếu tài nguyên không tồn tại | Quá trình tiếp tục; URL lỗi có trong báo cáo. |
| 8 | Nhấn Dừng trong giao diện | Dừng ở ranh giới yêu cầu; giữ lại các tệp đã tải. |

**Minh họa đề xuất:** chụp giao diện nhập URL, log sau khi tải, cây thư mục kết quả, nội dung `crawl_report.json`, và trang mở trong trình duyệt khi ngoại tuyến. Ghi URL thử nghiệm, ngày chạy, phiên bản Python, số trang/tài nguyên và lỗi quan sát được.

## 9. Đánh giá

### Ưu điểm

- Bao phủ đúng luồng chính của đề tài: thu thập nhiều cấp, tải tài nguyên, khử trùng lặp và chuyển liên kết cục bộ.
- Cấu hình độ sâu 0–2, giới hạn trang và timeout.
- Có cả giao diện desktop và CLI; báo cáo JSON hỗ trợ kiểm tra kết quả.
- Tách rõ trang HTML cùng site khỏi tài nguyên CDN ngoài site.

### Hạn chế

- Nội dung được tạo sau khi JavaScript thực thi chưa được phát hiện như một crawler trình duyệt.
- Quy tắc import JavaScript dựa trên biểu thức chính quy và không thay thế trình phân tích cú pháp JavaScript.
- Chính sách CORS, CSP, service worker, mixed content hoặc quyền truy cập `file://` của trình duyệt có thể ảnh hưởng một số website.
- Website có xác thực, CAPTCHA, tải vô hạn hoặc nhiều URL sinh tự động cần cơ chế bổ sung.
- Tệp đầu ra hiện lưu tuần tự; lượt tải website lớn sẽ mất thời gian.

## 10. Hướng phát triển

1. Bổ sung hàng đợi tải song song có giới hạn và giới hạn dung lượng tệp.
2. Thêm tùy chọn tải/không tải một số loại tài nguyên và danh sách loại trừ URL.
3. Hỗ trợ sitemap XML để khám phá trang có liên kết không xuất hiện trong HTML.
4. Dùng trình duyệt headless khi cần thu thập nội dung được dựng bằng JavaScript.
5. Thêm tiếp tục lượt tải dở dang, bảng thống kê và xuất báo cáo HTML.
6. Viết kiểm thử tự động với máy chủ HTTP giả lập để kiểm tra depth, khử trùng lặp và ánh xạ tài nguyên.

## 11. Kết luận

Đồ án đã thiết kế một chương trình tải website tĩnh theo phạm vi độ sâu, lấy trang HTML cùng tên miền và tài nguyên đi kèm, loại URL trùng, ánh xạ tệp và viết lại liên kết để mở ngoại tuyến. Giao diện Tkinter và CLI giúp sử dụng trong các tình huống khác nhau; báo cáo JSON hỗ trợ theo dõi lỗi. Các giới hạn chính nằm ở nội dung động và chính sách bảo mật của trình duyệt, có thể được cải thiện ở các phiên bản tiếp theo.

## Tài liệu tham khảo

1. Python Software Foundation, *Python Documentation*, https://docs.python.org/3/.
2. Requests contributors, *Requests: HTTP for Humans*, https://requests.readthedocs.io/.
3. Leonard Richardson, *Beautiful Soup Documentation*, https://www.crummy.com/software/BeautifulSoup/bs4/doc/.
4. Tim Berners-Lee et al., *Uniform Resource Identifier (URI): Generic Syntax*, RFC 3986, https://www.rfc-editor.org/rfc/rfc3986.
