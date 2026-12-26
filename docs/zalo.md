# Tấm · Hỏi đáp Zalo trên Windows

## Bắt đầu

Khởi động bằng `python run.py` ở thư mục dự án và mở [Tấm trên máy này](http://127.0.0.1:3000). Dùng một hồ sơ trình duyệt thường, giữ nguyên địa chỉ này. Mở **Dữ liệu** để xem thư mục nhận bản xuất, số tin, số tệp và mốc cập nhật. Chọn **Giỏ ký ức** nếu muốn trở lại ứng dụng cũ, nơi có bộ nhớ, giọng nói và Telegram riêng.

**Tình trạng kết nối.** Trên máy kiểm thử có bản Zalo PC 26.12.10.3817. Thư mục nhận tệp mặc định trống. Chưa thấy nguồn hội thoại đọc được trong các vị trí đã kiểm tra. Không mở kho tin nội bộ, không dùng phiên đăng nhập của Zalo và không nhập dữ liệu cá nhân trong quá trình kiểm thử. Tấm tự theo dõi bản hội thoại đọc được trên đĩa. Tính năng này chưa kết nối trực tiếp hộp thư cá nhân đang mở trong Zalo PC.

## Ba cách đồng bộ Zalo

1. **Tự động đồng bộ Zalo Web (khuyên dùng):** Cài tiện ích trong thư mục `zalo-extension` một lần trên Chrome hoặc Edge (`chrome://extensions` → bật Chế độ nhà phát triển → Tải tiện ích đã giải nén), sau đó bấm **Dữ liệu → Tạo mã ghép nối** và dán vào biểu tượng tiện ích Tấm. Khi mở `chat.zalo.me`, tin nhắn mới tự động đồng bộ về máy; bấm biểu tượng tiện ích để dùng nút **Quét các chat gần đây** hoặc **Quét lịch sử chat đang mở (tối đa 3 tháng)**.
2. **Tự động đồng bộ thư mục tài liệu Zalo (Zalo Received Files):** Trong mục **Dữ liệu**, bật **Tự động đồng bộ tài liệu Zalo** cho thư mục `Documents\Zalo Received Files` (hoặc bất kỳ thư mục tài liệu nào bạn chọn, hoặc đặt `ZALO_FILES_DIR` trong `.env`). Mặc định tự quét **mỗi 1 giờ** (`ZALO_SYNC_SECONDS=3600`), hoặc chuyển sang **Chỉ quét khi tôi yêu cầu** (`0`) ngay trong giao diện. Tấm chỉ đọc tệp PDF, DOCX, XLSX, TXT, ảnh trong 3 tháng gần nhất và bỏ qua các tệp không thay đổi.
3. **Nhập bản xuất thủ công / thư mục inbox:** Bấm **Dữ liệu → Nhập hội thoại** để chọn tệp JSON, JSONL hoặc CSV (UTF-8, tối đa 64 MB), hoặc đặt bản xuất vào `backend/data/zalo/inbox` (hoặc `ZALO_INBOX` trong `.env`). Tệp đính kèm nằm trong `attachments` cạnh bản xuất. Tấm bỏ qua liên kết ra ngoài.

Dùng thư mục riêng chỉ chứa hội thoại được chọn. Không đặt cả ổ đĩa, thư mục tải xuống chung hoặc thư mục dữ liệu nội bộ của Zalo làm nguồn. Tấm không ghi vào tệp gốc. Người dùng quản lý và bảo vệ các bản xuất gốc, kể cả sau khi dữ liệu trong kho Tấm hết hạn.

## Dạng bản xuất có thể đọc

Đây là định dạng đầu vào của Tấm. Chưa xác nhận Zalo PC trên máy này có thể tạo đúng định dạng đó. Tệp sao lưu độc quyền hoặc tệp nén không được hỗ trợ. Nếu chỉ có thư mục tệp tải về thiếu tin gốc thì Tấm sẽ không tự gán người gửi hay ngày gửi.

Ví dụ giả lập có một tin và một tệp. Thay thời điểm bằng ngày gửi thật của nguồn. Mẫu cố định sẽ hết hạn sau ba tháng.

```json
{
  "conversation_id": "lop-01",
  "conversation": "Nhóm đồ án",
  "exported_at": "2026-12-24T20:25:00+07:00",
  "messages": [
    {
      "id": "tin-001",
      "sender_id": "tv-007",
      "sender": "Minh",
      "sent_at": "2026-12-24T20:15:00+07:00",
      "text": "Nộp báo cáo trước 17h thứ Sáu.",
      "attachments": ["do-an/huong-dan.pdf"]
    }
  ]
}
```

Đặt tệp mẫu tại `inbox/lop-01.json` và tài liệu tại `inbox/attachments/do-an/huong-dan.pdf`. Cũng có thể dùng mảng các tin, JSONL mỗi dòng một tin hoặc CSV có hàng tiêu đề `conversation_id,conversation,id,sender_id,sender,sent_at,text,file`. Nếu dùng CSV thì `file` là đường dẫn một tệp.

- Giữ mã cuộc hội thoại và mã tin ổn định qua các lần xuất. Tấm nhận thêm các trường tương đương `thread_id`, `message_id`, `from_id`, `from`, `timestamp`, `date`, `content`. Cần mã người gửi ổn định để nhận diện cùng một người qua nhiều tin.
- Thời điểm theo ISO 8601 hoặc Unix giây, mili giây. Ngày thiếu múi giờ được hiểu theo giờ Việt Nam. Tệp thiếu ngày gửi gốc, gửi quá ba tháng hoặc nằm trong tương lai được bỏ qua.
- Khi sửa, giữ ngày gửi gốc và thêm `updated_at` mới hơn. Khi thu hồi, cung cấp `recalled: true` hoặc `status: "recalled"` cùng mã tin và cuộc. Vắng mặt trong bản xuất không chứng minh đã thu hồi. Nếu các phiên bản khác nội dung mà không xác định được thứ tự, Tấm tạm loại tin xung đột. Lần xuất sau cần thời điểm cập nhật rõ ràng.
- Bộ đọc tệp hiện hỗ trợ văn bản, Markdown, JSON, CSV, PDF có lớp chữ, DOCX, XLSX và một số ảnh, âm thanh nếu đã cài bộ nhận dạng trên máy. Giới hạn 10 MB mỗi tệp, 150 trang PDF, 5.000 hàng mỗi bảng và 120.000 ký tự. Chưa đọc nội dung video, PPTX hay tài liệu được khóa.
- Tấm bỏ qua bản xuất không đổi. Khi bản xuất bị ghi lại hoặc thư mục tệp kèm thay đổi, Tấm có thể đọc lại danh sách tin để đối chiếu, nhưng chỉ lập chỉ mục lại mục thay đổi. Nếu bản xuất lỗi, giữ mốc nhập thành công trước đó. Mốc bản xuất do trường `exported_at` cung cấp và không bảo đảm Zalo đã đồng bộ toàn bộ tin.

## Quyền riêng tư và giới hạn

- Kho `backend/data/zalo/local.sqlite3` tách khỏi Giỏ ký ức. Nội dung nguồn, liên kết danh tính và lượt hỏi đáp được bảo vệ bằng DPAPI của người dùng Windows. Chỉ mục từ dùng HMAC. Thời gian, số lượng, quan hệ mã nội bộ và trạng thái đồng bộ vẫn là siêu dữ liệu trong SQLite. Ứng dụng không chống được người có toàn quyền trên tài khoản Windows đang đăng nhập.
- Kho ghép với hồ sơ trình duyệt đầu tiên qua tệp `browser.dpapi`. Không chia sẻ hồ sơ hoặc xóa bộ nhớ trang. Nếu mất hồ sơ, dừng Tấm, đổi tên tệp ghép trong thư mục kho và mở lại từ trình duyệt tin cậy để ghép mới. Cuộc trò chuyện của phiên trước vẫn tách riêng và hết hạn theo lịch.
- Mỗi lần hỏi, Tấm tra cứu cục bộ theo từ khóa, thời điểm, người gửi và nguồn của lượt trước. Tên trùng có thể cần làm rõ. Chỉ giá trị nhạy cảm được yêu cầu trực tiếp và xác định được mới hiện tạm. Không dùng Tấm để lưu mật khẩu, OTP hoặc mã truy cập. Kiểm tra nguồn khi câu trả lời ảnh hưởng quyết định quan trọng.
- Gemini Hydrogen nhận một phần câu hỏi và trích đoạn sau khi lọc trên máy. Tấm chỉ chuyển một tập từ vựng giới hạn và một số biểu thức thời gian. Từ ngoài danh sách có thể mất nghĩa. Cơ chế che theo mẫu không bảo đảm nhận diện mọi bí mật hoặc loại bỏ khả năng suy ra danh tính từ ngữ cảnh. Có thể tắt hẳn bằng `ZALO_AI=false` trong `.env` rồi khởi động lại. Khi không gọi được mô hình, Tấm hiện trích đoạn đã lọc tại chỗ.
- Tấm dùng một phiên AGY riêng với quy tắc hạn chế công cụ theo [tài liệu quyền của Antigravity CLI](https://antigravity.google/docs/permissions/?tab=cli). Không đặt dữ liệu cá nhân trong thiết lập chung của CLI. Bản xuất và bảng đối chiếu không được đính kèm vào yêu cầu. Quy tắc ba tháng áp dụng cho kho trên máy, không điều khiển lưu trữ của bên cung cấp AI.
- Hết ba tháng theo lịch, Tấm dọn từng nguồn và mã người liên quan khi hết tham chiếu. Nhật ký tính riêng từ lúc hỏi. Khi nguồn thay đổi hoặc hết hạn, phản hồi cũ có thể được thay bằng thông báo để người dùng hỏi lại. Thời điểm quét lại do `ZALO_SYNC_SECONDS` điều khiển. Đặt 0 để tắt tự quét. Dọn dữ liệu hết hạn vẫn hoạt động.

## Kiểm thử và dừng

Chạy từ thư mục dự án. Bài kiểm thử trình duyệt cần Chrome, hai cổng 3000 và 8000 trống và bản dựng frontend. Các bài thử dùng kho tạm và dữ liệu giả lập.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/check_zalo.py
Pop-Location
Push-Location frontend
npm.cmd run check
npm.cmd run build
node tests/zalo-smoke.cjs
Pop-Location
```

Thêm `--gemini` vào lệnh chạy `scripts/check_zalo.py` khi muốn kiểm tra kết nối với Gemini bằng câu hỏi giả lập. Nghiệm thu thật cần đối chiếu số tin, ngày gửi và tệp với nguồn thực tế, sau đó kiểm tra thêm một lần cập nhật và một lần nhập trùng.

Nhấn Ctrl+C trong cửa sổ chạy để dừng Tấm. Khi cần trở lại chức năng cũ, tắt quét và AI Zalo rồi mở `/memory`. Kho cũ và kho Zalo độc lập. Không khôi phục bản sao dữ liệu hết hạn khi đổi phiên bản.
