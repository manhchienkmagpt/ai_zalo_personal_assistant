# Tấm · Trợ lý Zalo cá nhân

Màn hình chính giúp bạn hỏi về tin nhắn và tệp trong các bản hội thoại Zalo đọc được trên máy. Tấm giữ ba tháng gần nhất. Bấm **Dữ liệu** để kiểm tra nguồn, nhập JSON, JSONL, CSV hoặc mở Giỏ ký ức cũ. Xem [hướng dẫn dữ liệu, bảo mật và kiểm thử](docs/zalo.md) trước khi nhập. Chưa xác minh được khả năng đọc trực tiếp hộp thư Zalo PC hoặc bản sao lưu riêng của Zalo.

![Chế độ game](docs/tam-zalo.png)

Chọn **Nhật ký** để đọc các lượt trong cuộc hiện tại, **Lịch sử** để đổi cuộc, **Chatbot** để đổi chế độ. Khi ở chế độ game, bấm lời thoại hoặc Space để hiện trọn đoạn rồi chuyển đoạn. Mục [Giỏ ký ức](http://127.0.0.1:3000/memory) có dữ liệu, AI và kênh thoại riêng. Các tính năng ghi nhớ, Telegram và giọng nói mô tả bên dưới thuộc phần cũ.

## Chạy trên máy đã cài

Mở PowerShell tại thư mục dự án và chạy `python run.py`. Vào [Tấm](http://127.0.0.1:3000) hoặc [tài liệu API](http://127.0.0.1:8000/docs). Nhấn Ctrl+C trong cửa sổ chạy để dừng cả hai dịch vụ. Chạy một tiến trình backend để tránh trùng lịch nhắc và Telegram polling.

### Cài mới trên Windows

Đã kiểm tra với Python 3.14.2, Node 24 và SQLite FTS5. Cần có Antigravity CLI trên PATH và đăng nhập bằng `agy login` để dùng Gemini. Có thể dùng chế độ cục bộ khi chưa đăng nhập.

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements.txt -r backend/requirements-ml.txt
backend/.venv/Scripts/python backend/scripts/prepare_models.py ocr whisper embedding
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
python run.py
```

Tệp cấu hình là `.env` ở gốc dự án. Nếu cần chỉnh, sao chép từ `.env.example` khi chưa có tệp. Khởi động lại sau khi sửa. Để sửa code giao diện, chạy `npm.cmd --prefix frontend run dev` và chạy `.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1` trong thư mục backend ở cửa sổ khác. Build lại sau khi sửa để `run.py` dùng bản mới.

## Trình diễn nhanh

1. Vào **Kho tri thức** và chọn **Nạp demo 3 tháng**. Bộ mẫu có 35 sự kiện và 3 tài liệu MD, PDF, CSV. Có thể gỡ riêng bộ mẫu. Các hội thoại phát sinh khi dùng thử vẫn được lưu.
2. Trong **Đồ thị ký ức**, nhấn phát hoặc kéo thanh thời gian. Chọn một nút hoặc cạnh để mở nguồn. Kéo nút để sắp xếp, cuộn để phóng to.
3. Trong **Trò chuyện**, hỏi “Trước đây mình từng định dùng cơ sở dữ liệu gì cho đồ án, và sau đó vì sao mình đổi?”. Mở một trích dẫn để xem ngày và ký ức thay thế. Nút hình ngôi nhà đưa bạn về màn hình chào.
4. Nhấn **Gọi Tấm** trong Chrome hoặc Edge, cấp quyền micro và nói “Hôm nay mình đổi lịch tập gym sang 6 giờ sáng”. Có thể nói chen để ngắt lời. Chờ thông báo ghi nhớ trước khi hỏi lại. Nút giữ mic ở ô nhập sẽ điền lời nói để bạn duyệt trước khi gửi.
5. **Dòng thời gian** hỗ trợ tìm kiếm, lọc, sửa, xóa và tổng hợp tuần. Tài liệu giới hạn 10 MB, văn bản 120.000 ký tự. OCR áp dụng cho ảnh có chữ. PDF scan cần chuyển thành ảnh hoặc PDF có lớp văn bản. URL cần là bài viết HTML hoặc văn bản công khai.

## Cấu hình và dữ liệu

- `AGY_ENABLED=true` dùng `gemini-4-hydrogen-medium` với `--effort medium`. CLI nhận tiếng Việt qua stdin bằng `stream-json` ở cả đầu vào và đầu ra. Ở bản đã thử, không kết hợp giao thức này với `-p`. Khi tắt hoặc CLI lỗi, ứng dụng tra cứu cục bộ và dùng quy tắc đơn giản để ghi nhớ.
- SQLite nằm trong `backend/data/memory.db`. Hệ thống lưu thời điểm xảy ra, thời điểm nhập và khoảng hiệu lực. Các lựa chọn cùng khóa chủ đề được nối theo ngày, kể cả khi nhập không đúng thứ tự. Sửa trực tiếp là đính chính nội dung tại chỗ. Để lưu lịch sử thay đổi, hãy kể cho Tấm quyết định mới. Ký ức gốc và demo có chuỗi lịch sử riêng.
- Tìm kiếm kết hợp vector, FTS5, đồ thị hai bước và thời gian. Mặc định tự dùng MiniLM khi tìm thấy bộ trọng số đã chuẩn bị. Đặt `EMBEDDING_MODEL=` để dùng n-gram. Khi đổi bộ mã hóa, chỉ mục vector được tính lại lúc khởi động. Trọng số Whisper base, MiniLM và OCR nằm dưới `backend/data/models`. PyAV 16.1 tương thích với faster-whisper 1.2.1.
- Ứng dụng dành cho **một người dùng trên máy cá nhân**. Chỉ lắng nghe trên loopback, không có đăng nhập Web hoặc mã hóa cơ sở dữ liệu. Không mở cổng ra mạng. Bộ lọc che một số mẫu OTP, thẻ, khóa và mật khẩu, có thể bỏ sót. Không nhập bí mật. Mặc định chỉ lưu nội dung đã trích xuất và tóm tắt. `STORE_ORIGINALS=true` giữ bản gốc trong vault nếu văn bản trích ra không có dấu che. Xóa ký ức không xóa lịch sử trò chuyện, tài liệu nguồn hay dữ liệu của dịch vụ bên ngoài.
- Khi bật agy, câu hỏi, trích đoạn ký ức, lịch sử gần nhất và nội dung cần trích xuất có thể được gửi tới Gemini. CLI chạy trong thư mục tạm với cờ sandbox, dùng tài khoản cục bộ. Chỉ nhập tài liệu tin cậy. Edge TTS gửi văn bản cần đọc đến dịch vụ giọng nói. Web Speech có thể xử lý âm thanh trên dịch vụ trình duyệt. Khi thiếu Web Speech, máy chủ dùng Whisper cục bộ. Phiên âm và OCR có thể sai dấu, tên hoặc số.
- Ảnh mẫu sinh viên nằm ở `frontend/public/tam-student.png`. Sáu tư thế toàn thân của Tấm nằm trong `frontend/public/tam-student-sprites.png`. Hiệu ứng chuyển động tôn trọng tùy chọn giảm chuyển động của hệ điều hành. Lời dẫn mặc định ở `backend/app/config.py`, có thể thay bằng `PERSONA`.

## Telegram

Đặt `TELEGRAM_BOT_TOKEN` và `TELEGRAM_ALLOWED_USER_IDS` trong `.env`. Chỉ cho phép ID số của chính bạn. Các ID cách nhau bằng dấu phẩy dùng chung kho ký ức. Chỉ tin nhắn riêng từ tài khoản trong danh sách được xử lý. Không có token hoặc không có ID thì bot tắt. Không cần webhook. Lệnh `/start` gửi ảnh gốc của Tấm và hướng dẫn. Không tự đổi ảnh hồ sơ Telegram.

- Gửi tin nhắn, ghi âm, tệp, ảnh hoặc URL. Dùng `/remember nội dung`, `/recall câu hỏi`, `/timeline 7`, `/remind 20m Ôn bài`, `/remind 21:00 Ôn bài`, `/digest`, `/status`. Bật `TELEGRAM_VOICE_REPLY=true` nếu muốn nhận giọng đọc. Lịch nhắc theo giờ Việt Nam, tổng hợp tuần lúc 20 giờ Chủ nhật khi ứng dụng đang chạy.
- Chỉ định thư mục riêng trong `ALLOWED_LOCAL_DIRS`, chẳng hạn `D:\GhiChu;D:\BaiGiang`. Bỏ trống để tắt truy cập tệp. Lệnh `/ls`, `/find_file`, `/read_doc`, `/ingest_local` chỉ làm việc trong vùng cấp phép. Đường dẫn tương đối tính từ thư mục đầu tiên. `/save_note Ý tưởng | Nội dung` ghi thêm Markdown ở thư mục đầu tiên. Chỉ cấp thư mục dành riêng cho bot, tránh thư mục có liên kết, dữ liệu nhạy cảm hoặc người khác có quyền sửa.

## Kiểm thử

```powershell
backend/.venv/Scripts/python -m pytest backend/tests -q
backend/.venv/Scripts/python backend/scripts/verify_agy.py
backend/.venv/Scripts/python backend/scripts/check_demo.py
npm.cmd --prefix frontend run check
npm.cmd --prefix frontend run build
Set-Location frontend
node scripts/smoke.mjs
```

Hai script kiểm tra AI dùng dữ liệu giả và cần mạng. Bài kiểm thử trình duyệt cần Chrome, hai cổng 3000 và 8000 đang trống, chạy trong thư mục dữ liệu tạm với Gemini và Telegram tắt. Kiểm tra riêng micro, ngắt lời và Telegram trên thiết bị thực sau khi cấp quyền hoặc cấu hình bot.
