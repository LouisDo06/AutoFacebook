# Quy trình dựng và bàn giao video bằng AI

**Trạng thái** Đã chốt sau lần thử với video giới thiệu sản phẩm của chị Hoa, ngày 28/11/2026.

Tài liệu này là bối cảnh vận hành cho project mới. Đặt file ở thư mục gốc của project và yêu cầu Codex đọc trước mỗi job. Codex hỗ trợ thực hiện từng chặng. Orchestrator Python kiểm tra yêu cầu, đăng ký job và lưu trạng thái. Khi triển khai thêm tự động hóa, lấy các bước và điều kiện chuyển trạng thái dưới đây làm yêu cầu.

## 1. Phạm vi và quy tắc kích hoạt

- Chỉ bắt đầu khi người dùng chủ động yêu cầu dựng và chỉ định `project_id`, các file nguồn cụ thể, một video mẫu và yêu cầu đầu ra. Kiểm tra file tồn tại, đọc được, có luồng video, đúng thư mục và đúng yêu cầu. Thiếu dữ liệu thì hỏi đúng mục còn thiếu.
- Chỉ phân tích các file nguồn được chỉ định. File mới, đồng bộ thư mục hoặc khởi động máy đều nằm ngoài cơ chế kích hoạt. Giữ nguyên video gốc và lưu mọi bản dựng theo phiên bản.
- Lưu `job_id`, nguồn và mẫu đã chọn, yêu cầu đầu ra, agent hiện tại, trạng thái, số lần sửa và mốc thời gian vào SQLite. Khi chạy lại cùng yêu cầu, dùng lại khóa yêu cầu và tiếp tục job hiện có từ bước có bằng chứng hoàn thành gần nhất. Nếu đổi đầu vào hoặc nội dung yêu cầu, đăng ký job mới.
- Trao đổi giữa các chặng qua JSON có schema. Mỗi lần render có kế hoạch dựng, log, video và báo cáo QC tương ứng. Có thể hình dung mỗi job như một hồ sơ sản xuất, trong đó phiếu duyệt phải gắn đúng với bản phim được giao.

## 2. Luồng đã chốt

```mermaid
flowchart TD
    U["Người dùng chỉ định project, source và mẫu"] --> V{"Đầu vào hợp lệ?"}
    V -->|Thiếu hoặc lỗi| W["Báo lỗi và chờ người dùng bổ sung"]
    W --> V
    V -->|Hợp lệ| J["Orchestrator ghi job_id vào SQLite"]
    J --> A1["Agent 1 phân tích source và đề xuất đoạn"]
    A1 --> A2["Agent 2 đối chiếu source với video mẫu"]
    A2 --> H["Người dùng chốt đoạn và hướng dựng"]
    H --> A3["Agent 3 lập kế hoạch và render bằng Remotion + FFmpeg"]
    A3 --> A5["Agent 5 kiểm tra và lưu báo cáo theo phiên bản"]
    A5 --> Q{"Kết quả QC"}
    Q -->|Cần xác minh lời| R["Người dùng nghe và xác nhận"]
    R --> A5
    Q -->|NEEDS_REVISION hoặc FAIL| T{"Còn lượt sửa?"}
    T -->|Có, tối đa 2 lần sửa| A3
    T -->|Hết lượt| F["FAILED và báo người dùng"]
    Q -->|Từ 85 điểm và đạt mọi điều kiện bắt buộc| P["QC_APPROVED"]
    P --> A4["Agent 4 tải bản đã duyệt lên Google Drive"]
    A4 --> M["Xác minh tệp, lưu biên bản và cấp DELIVERED"]
    M -.-> FB["Cộng sự tải video và đăng Facebook thủ công"]
```

| Vai trò | Việc cần làm | Bằng chứng đầu ra |
|---|---|---|
| **Agent 1 · Source Analyst** | Dùng FFprobe/FFmpeg và các phương pháp phân tích phù hợp để kiểm tra hình, tiếng, nội dung và chất lượng. Đề xuất đoạn hay, hook, cảnh trám hoặc đoạn kết kèm mốc vào–ra và lý do. Ghi rõ nội dung nghe hoặc nhìn chưa chắc chắn. | `source_analysis.json` |
| **Agent 2 · Reference Analyst** | Đọc báo cáo nguồn và phân tích mẫu đã chỉ định. Ghi mốc của hook, nhịp kể, cắt cảnh, chữ, màu và âm thanh có thể kiểm chứng. Nêu kỹ thuật có thể áp dụng trực tiếp, cần biến đổi hoặc thiếu cảnh để áp dụng. Chỉ học kỹ thuật dựng, dùng tài sản từ nguồn của job hoặc tài sản được phép. | `reference_analysis.json` |
| **Người dùng** | Chọn đoạn hoặc chủ đề từ đề xuất, chốt mục tiêu và yêu cầu đầu ra. Xác nhận tên, lời thoại hoặc thông tin trọng yếu khi QC cần nghe lại. | Xác nhận trong chat hoặc hồ sơ job |
| **Agent 3 · Video Editor** | Dùng hai báo cáo và đoạn đã chọn để lập timeline có mốc nguồn, crop, chữ, âm thanh, màu và thông số xuất. Remotion dựng bố cục và hiệu ứng. FFmpeg xử lý media, âm thanh và encode theo kế hoạch. Khi sửa, dùng lỗi và timestamp từ QC để tạo phiên bản tiếp theo. | `editing_plan.json`, log render, MP4 theo phiên bản |
| **Agent 5 · Quality Control** | Kiểm tra độc lập bản render bằng FFprobe/FFmpeg và xem, nghe các đoạn cần đánh giá. Ghi điểm, kết quả kiểm tra bắt buộc, lỗi kèm timestamp và hành động tiếp theo. Agent 3 thực hiện mọi thay đổi bản dựng. | `qc_report.json`, bản MP4 đã duyệt |
| **Agent 4 · Delivery Manager** | Kiểm tra đúng job, phiên bản và trạng thái `QC_APPROVED`. Tải đúng MP4 đã duyệt lên thư mục Drive đã xác nhận, đối chiếu thư mục và dung lượng, lưu file ID và URL rồi báo hoàn tất. | `delivery_manifest.json` và liên kết Google Drive |

## 3. QC và điều kiện chuyển trạng thái

**Điều kiện bắt buộc** File giải mã được toàn bộ, đúng độ phân giải, tỉ lệ, FPS, codec và thời lượng theo brief. Hình và tiếng đúng nguồn, có track âm thanh nếu được yêu cầu, phần lời trọng yếu đã được xác minh, bản dựng đáp ứng các ràng buộc nội dung và không có lỗi render nghiêm trọng. Đối chiếu đúng phiên bản tệp trước khi duyệt.

| Nhóm | Điểm tối đa | Căn cứ cho điểm tối đa |
|---|---:|---|
| Kỹ thuật | 20 | Thông số file khớp brief và giải mã toàn bộ thành công. |
| Hình ảnh và màu | 20 | Bố cục giữ rõ chủ thể, hình không méo, không có khung đen ngoài chủ ý, cân bằng trắng và phơi sáng nhất quán. Kiểm tra vùng sáng, vùng tối và màu sản phẩm trên các cảnh đại diện. Ghi timestamp khi chi tiết bị mất hoặc màu lệch. |
| Dựng | 20 | Hook, nhịp cắt, thứ tự ý và đoạn kết phù hợp brief. Cảnh trám hỗ trợ câu chuyện và không còn đoạn thừa rõ rệt. |
| Âm thanh | 15 | Đo và lưu loudness tích hợp bằng LUFS, true peak bằng dBTP. Đối chiếu với mục tiêu của brief. Lời rõ, hình môi khớp tiếng, các đoạn cắt không làm mất câu và nhạc hoặc hiệu ứng không lấn giọng. |
| Chữ và animation | 10 | Chính tả đúng, chữ đọc đủ lâu, đủ tương phản, nằm trong khung và không che chi tiết quan trọng. |
| Nội dung và áp dụng mẫu | 15 | Đúng đoạn, đúng thông tin nguồn và mục tiêu. Mở đầu, nhịp kể hoặc kỹ thuật học từ mẫu phù hợp với cảnh quay thực tế. |

- **`PASS`** khi đạt ít nhất **85/100** và mọi điều kiện bắt buộc đều đạt. Lưu bản được duyệt và cấp `QC_APPROVED`.
- **`REVIEW_REQUIRED`** khi cần người dùng xác minh, ví dụ công cụ nhận dạng giọng nói cho hai kết quả khác nhau về tên sản phẩm. Ghi xác nhận và đánh giá lại cùng phiên bản nếu file không đổi. Việc nghe xác minh không tính là một lượt render lại.
- **`NEEDS_REVISION`** khi đạt từ 70 đến dưới 85 điểm và mọi điều kiện bắt buộc đều đạt. **`FAIL`** khi dưới 70 hoặc có điều kiện bắt buộc không đạt. Agent 3 nhận báo cáo lỗi và được sửa tối đa **2 lần sau v1**. Mỗi lần sửa có render và QC riêng. Việc duyệt lại hết lượt mà vẫn chưa đạt dẫn đến `FAILED` và báo cho người dùng.
- **`DELIVERED`** chỉ cấp khi tệp đúng bản đã hiện diện trên Drive, thông tin đối chiếu khớp và biên bản đã lưu. Nếu tải lên gián đoạn, kiểm tra tệp tồn tại trước khi thử lại để tránh trùng. Cộng sự tải video và đăng Facebook thủ công. Job video chính thức kết thúc ở Drive, ngoài luồng Google Sheets `ready` của Publisher.

## 4. Vị trí tệp theo job

Mọi đường dẫn dưới đây tính từ thư mục gốc của project. Thay `<project_id>`, `<job_id>` và `vN` theo lần chạy.

| Vị trí | Nội dung |
|---|---|
| `01_SOURCE/<project_id>/raw_videos/` và `audio/` | Nguồn quay và âm thanh được chỉ định |
| `02_REFERENCES/<phong_cach>/` | Video mẫu |
| `04_WORKSPACE/jobs.sqlite3` | Yêu cầu và trạng thái job |
| `04_WORKSPACE/<project_id>/<job_id>/` | Hai báo cáo phân tích và hồ sơ dựng trong thư mục `vN/` |
| `03_OUTPUT/<project_id>/<job_id>/vN/` | File render |
| `05_REVIEW/<project_id>/<job_id>/vN/` | Báo cáo QC và bản đã duyệt trong `approved/` |
| `06_DELIVERY/<project_id>/<job_id>/vN/` | Biên bản giao file với job ID, phiên bản, trạng thái, file ID, URL, dung lượng và thời điểm giao |

## 5. Mẫu yêu cầu cho project chính thức

```text
Đọc QUY_TRINH_AI_VIDEO_PIPELINE.md và bắt đầu một job theo tài liệu.

Project ID                 <tên project>
Video nguồn cụ thể         <tên hoặc đường dẫn từng file>
Video mẫu                  <tên hoặc đường dẫn một file>
Mục tiêu / đối tượng xem   <video cần truyền đạt điều gì, cho ai>
Kỹ thuật muốn học từ mẫu   <ví dụ cách mở đầu và nhịp kể>
Thông số đầu ra            <tỉ lệ, thời lượng, độ phân giải, FPS nếu có>
Yêu cầu hình và tiếng      <lời, chữ, âm nhạc, màu, loudness nếu có>
Thư mục Drive bàn giao     <thư mục đã xác nhận cho project mới>

Bước đầu hãy kiểm tra đầu vào, phân tích source và đề xuất đoạn kèm timestamp.
Chờ tôi chọn đoạn rồi mới lập kế hoạch dựng và render.
```

## 6. Phạm vi đã kiểm chứng qua lần thử

Video chị Hoa dùng một nguồn và một mẫu. v1 đạt **82/100** và cần sửa vì lệch hình môi và lời. Sau một lần sửa và xác nhận phần lời của người dùng, v2 dài **15,6 giây**, tỉ lệ **9:16**, **720 × 1280**, **30 fps**, đạt **95/100** và đã được xác nhận `DELIVERED` trên Drive. Audio đo được **−16,3 LUFS** và **−1,6 dBTP**. Đây là số đo của lần thử. Mỗi project chính thức xác định thông số đầu ra theo brief của mình.

Lần thử hoàn thành qua các bước có Codex hỗ trợ và các điểm xác nhận của người dùng. Khi triển khai project mới, kiểm tra lại khả năng chạy từng chặng, tự điều phối toàn luồng, khôi phục sau gián đoạn và dừng đúng giới hạn sửa trên môi trường của project đó.
