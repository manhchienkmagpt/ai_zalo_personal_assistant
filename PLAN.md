# Kế hoạch Triển khai: AI Personal Memory ("Tấm")

## Goal Description

Xây dựng **Tấm** — một hệ thống **AI Personal Memory** (Trí nhớ cá nhân thông minh theo thời gian) ở quy mô **MVP / Đồ án trình diễn ấn tượng**, có khả năng:

1. **Ghi nhớ chủ động & đa phương thức**: Tiếp nhận tri thức từ trò chuyện trực tiếp (giọng nói & tin nhắn), tài liệu cá nhân, ảnh chụp, đường link web và tin nhắn từ Telegram.
2. **Liên kết tri thức (Knowledge Graph) & Tiến hóa theo thời gian (Temporal Memory)**: Không chỉ tìm kiếm văn bản (RAG tĩnh) mà xây dựng đồ thị thực thể – quan hệ có dấu thời gian hai chiều (*Bi-temporal*: thời điểm xảy ra & thời điểm ghi nhận), tự động phát hiện sự thay đổi sở thích/quyết định theo thời gian (*Supersedes / Contradicts*) và mô phỏng cơ chế củng cố ký ức.
3. **Trải nghiệm AI Companion sống động**: Giao diện Web có **nhân vật/quả cầu AI với animation nhẹ nhàng** phản hồi theo trạng thái (*idle, listening, recalling, speaking, happy*), hỗ trợ trao đổi trực tiếp bằng **nói chuyện (Voice)** hoặc **tin nhắn (Chat)**, kèm **Knowledge Graph tương tác có thanh trượt thời gian (Time Slider)** và **Memory Timeline**.
4. **Trợ lý từ xa qua Telegram Bot**: Kết nối 2 chiều với cùng một bộ não ký ức — trò chuyện, gửi voice/tài liệu/ảnh mọi lúc mọi nơi và thực thi các **lệnh điều khiển từ xa (Remote Commands)** có phân quyền an toàn.
5. **Lõi suy luận qua Antigravity CLI (`agy`)**: Sử dụng mô hình **Gemini Hydrogen** với mức suy luận **`effort: medium`** thông qua `agy` CLI cục bộ, kết hợp bộ tìm kiếm Hybrid cục bộ (FTS5 + Vector Embedding) để đạt tốc độ phản hồi nhanh và chi phí tối ưu.

---

## Nghiên cứu Phân loại Nguồn Tri thức Cá nhân (Personal Knowledge Taxonomy)

> [!NOTE]
> Phần này tổng hợp hệ sinh thái các loại dữ liệu/tài liệu cá nhân có thể nạp làm tri thức cho AI Personal Memory, phân loại theo mức độ giá trị thực tế và lộ trình hỗ trợ trong dự án.

### 1. Bản đồ 5 Nhóm Tri thức Cá nhân

| Nhóm tri thức | Ví dụ cụ thể trong đời sống hàng ngày | Định dạng dữ liệu | Giá trị ký ức tạo ra | Giai đoạn hỗ trợ |
| :--- | :--- | :--- | :--- | :--- |
| **1. Hội thoại & Suy nghĩ nhanh** *(Episodic)* | Tin nhắn chat với AI, nhật ký cuối ngày, ghi âm ý tưởng lúc đi đường, quyết định vừa đưa ra | Text chat, Voice Web, Telegram Voice (`.ogg`), Export chat Zalo/Telegram (`.json`, `.txt`) | Sự kiện theo ngày, cảm xúc, sở thích, lời hứa, người quen, ngữ cảnh đời sống | **Phase 1–2 (Cốt lõi)** |
| **2. Tài liệu Học tập & Công việc** *(Semantic)* | Slide bài giảng, báo cáo đồ án, giấy tờ/hóa đơn, CV, bài viết nghiên cứu, ghi chú Markdown/Obsidian | `.pdf`, `.docx`, `.md`, `.txt` | Kiến thức chuyên môn, thông tin dự án, mốc deadline, cấu trúc khái niệm | **Phase 2 (Cốt lõi)** |
| **3. Dữ liệu Cấu trúc & Kế hoạch** *(Structured)* | Bảng theo dõi chi tiêu, lịch học/thi, danh sách mục tiêu (OKR), thói quen, danh sách sách/phim | `.csv`, `.xlsx`, `.json` | Xu hướng theo thời gian, thống kê định lượng, tiến độ mục tiêu | **Phase 2 (Cốt lõi)** |
| **4. Tri thức Thị giác & Ảnh chụp** *(Visual)* | Screenshot bài đăng hay, ảnh hóa đơn/vé máy bay, ảnh chụp bảng trắng/vở ghi, ảnh chụp tin nhắn quan trọng | `.png`, `.jpg`, `.webp` (OCR / Vision) | Thông tin nằm trong ảnh mà người dùng hay chụp rồi "quên luôn trong thư viện" | **Phase 3 (Nâng cao)** |
| **5. Dấu vết Web & Nội dung lưu trữ** *(Curated Web)* | Link blog kỹ thuật, tài liệu tham khảo, bài báo, tóm tắt video YouTube gửi nhanh qua Telegram hoặc dán vào Web | URL (`http/https`) | Kiến thức đọc được theo thời gian, liên kết với các dự án đang làm | **Phase 3 (Nâng cao)** |

### 2. Những loại dữ liệu nên tránh hoặc xử lý cẩn thận
- **Thông tin nhạy cảm tuyệt đối**: Mật khẩu, mã OTP, khóa bí mật (private keys), số thẻ ngân hàng -> Cần bộ lọc **PII/Secret Redaction Guard** cảnh báo hoặc tự che trước khi lưu vào kho ký ức.
- **Tệp rác / log hệ thống quá lớn**: Không nạp nguyên file log hàng chục MB; chỉ trích xuất tóm tắt (summary) hoặc ghi chú do người dùng chủ động chọn.

### 3. Đề xuất Bộ dữ liệu Demo mẫu ("Synthetic 3-Month Personal Life Dataset")
Vì dữ liệu thật của một người mới dùng sẽ cần nhiều tuần mới thấy rõ sức mạnh của trí nhớ **theo thời gian**, dự án sẽ có sẵn một script nạp dữ liệu mẫu (`seed_demo_data.py`) mô phỏng **3 tháng cuộc sống thực tế của một sinh viên/kỹ sư AI** (có thể bật/tắt bằng 1 nút trên UI):
- ~35 mảnh ký ức sự kiện (nhật ký, đoạn chat, quyết định đổi công nghệ từ A sang B, thay đổi thói quen ngủ/tập gym, các cuộc gặp gỡ với đồng đội).
- 3 tài liệu mẫu (`.md` ghi chú ý tưởng đồ án, `.pdf` đề cương môn học/dự án, `.csv` bảng chi tiêu & mục tiêu tháng).
- Các cặp **mâu thuẫn có chủ đích theo thời gian** (VD: Tháng 10 dự định dùng PostgreSQL + Neo4j; Tháng 11 đổi sang SQLite + NetworkX để demo nhẹ hơn) nhằm trình diễn khả năng **Temporal Resolution & Knowledge Evolution** ngay lập tức trước hội đồng/người xem.

---

## Kiến trúc Hệ thống (System Architecture)

### 1. Kiến trúc Tổng thể (High-Level Architecture)

```mermaid
flowchart LR
    subgraph Channels["Kênh Tương tác"]
        WebUI["Web App (Next.js)\nAnimated Companion + Voice + Graph + Timeline"]
        TGBot["Telegram Bot\nChat + Voice + File + Remote Commands"]
    end

    subgraph Backend["Backend Core (Python FastAPI)"]
        API["REST API & WebSocket Hub"]
        VoiceSvc["Voice Engine\nSTT + Edge-TTS"]
        Ingest["Ingestion Pipeline\nPDF / DOCX / MD / CSV / URL / Image"]
        MemEngine["Temporal Memory Engine\nHybrid Retrieval + Graph Traversal + Consolidation"]
        Scheduler["Proactive Scheduler\nReminders & Weekly Digest"]
        AgyAdapter["AgyCliAdapter\nagy CLI (Gemini Hydrogen, effort=medium)"]
    end

    subgraph Storage["Lưu trữ Cục bộ (Local-First)"]
        SQLite["SQLite + FTS5\nMemories, Entities, Relations, Bi-temporal Logs"]
        VecIndex["Local Vector Index\nMultilingual Embeddings (NumPy / sqlite-vec)"]
        GraphMem["NetworkX Graph Projection\nMulti-hop + Personalized PageRank"]
        FileVault["Local File Vault\nRaw Uploaded Docs & Audio"]
    end

    WebUI <-->|HTTP / WebSocket| API
    TGBot <-->|Internal Async Calls| API
    API --> VoiceSvc
    API --> Ingest
    API --> MemEngine
    Scheduler --> TGBot
    Scheduler --> API

    Ingest --> MemEngine
    MemEngine --> AgyAdapter
    MemEngine <--> SQLite
    MemEngine <--> VecIndex
    MemEngine <--> GraphMem
    Ingest --> FileVault
```

### 2. Kiến trúc Trí nhớ Hai Luồng (Fast Path vs. Async Memory Path)

Để khắc phục độ trễ khi gọi subprocess `agy` CLI mà vẫn đảm bảo trí nhớ giàu ngữ nghĩa và liên kết chặt chẽ, mỗi lượt tương tác sẽ chạy theo mô hình **2 luồng bất đồng bộ**:

```mermaid
sequenceDiagram
    participant U as Người dùng (Web Voice / Telegram)
    participant API as FastAPI + WebSocket Hub
    participant Ret as Hybrid Retriever (Local < 50ms)
    participant Agy as agy CLI (Gemini Hydrogen / medium)
    participant BG as Background Memory Worker
    participant DB as SQLite + Vector + Graph

    U->>API: Gửi tin nhắn / Giọng nói
    API->>Ret: Truy vấn FTS5 + Vector + 1-2 Hop Graph + Time Decay
    Ret-->>API: Top-K Ký ức liên quan + Citations
    API-->>U: Trạng thái Companion = "recalling" (hiện các node ký ức)
    API->>Agy: Fast Path Prompt (Context + Retrieved Memories + Persona)
    Agy-->>API: Câu trả lời tự nhiên + Memory Citation IDs
    API-->>U: Stream câu trả lời + TTS Audio (Companion = "speaking")

    Note over API,BG: Chạy ngầm ngay sau khi phản hồi (không bắt user chờ)
    API->>BG: Đẩy lượt hội thoại vào hàng đợi
    BG->>Agy: Structured JSON Extraction (Facts, Entities, Relations, Time)
    Agy-->>BG: JSON có cấu trúc chuẩn Pydantic
    BG->>DB: Kiểm tra trùng lặp / Đóng valid_until nếu mâu thuẫn / Lưu Graph
    BG-->>U: WebSocket Event "memory_created" (Companion = "happy" + Toast)
```

### 3. Trạng thái Hoạt ảnh của AI Companion (`stateDiagram-v2`)

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> listening : Bật Micro / Đang thu âm
    listening --> thinking : Kết thúc nói / Gửi tin nhắn
    idle --> thinking : Nhận tin nhắn từ Chat hoặc Telegram
    thinking --> recalling : Retriever trả về các ký ức liên quan
    recalling --> speaking : Nhận phản hồi + Bắt đầu phát TTS
    recalling --> idle : Trả lời dạng text (tắt TTS)
    speaking --> happy : Vừa lưu được ký ức / liên kết mới
    speaking --> idle : Kết thúc phát giọng nói
    happy --> idle : Sau 2.5 giây
```

---

## User Review Required

> [!IMPORTANT]
> Trước khi bắt tay vào triển khai code, vui lòng xem xét và xác nhận **4 điểm kỹ thuật quan trọng** sau:
>
> 1. **Cơ chế gọi Antigravity CLI (`agy`)**:
>    - Trên máy hiện tại, `agy.exe` nằm tại `C:\Users\CHIEN\AppData\Local\agy\bin\agy.exe`.
>    - Hệ thống sẽ bọc `agy` qua một lớp adapter `AgyCliClient` sử dụng `asyncio.create_subprocess_exec`, truyền cờ `--model gemini-4-hydrogen --effort medium --output-format json -p ...` (đọc prompt dài an toàn qua `stdin` hoặc temp file UTF-8 để tránh giới hạn độ dài dòng lệnh trên Windows).
>    - **Bước kiểm chứng đầu tiên (Phase 0)** sẽ chạy trực tiếp `agy --help` và 1 câu test `agy models` / `agy -p` ngoài sandbox để khớp 100% tên cờ và ID model thực tế của phiên bản `agy` đang cài trên máy bạn.
> 2. **Tương thích Python 3.14 trên Windows**:
>    - Máy hiện đang dùng **Python 3.14.2** và **Node v24.19.0**. Một số thư viện C/C++ ML như `faster-whisper` hoặc `onnxruntime` đôi khi chưa có prebuilt wheel cho Python 3.14.
>    - **Giải pháp chủ động**:
>      - Kho Vector & Hybrid Search dùng **SQLite FTS5 + NumPy Cosine Index** (100% tương thích Python 3.14, siêu nhẹ, không cần cài Docker/Neo4j/Qdrant Server).
>      - Với **Voice trên Web**: Ưu tiên **Web Speech API (`vi-VN`)** trực tiếp trên trình duyệt (độ trễ gần bằng 0, hoạt động ngay trên Chrome/Edge) + **Edge-TTS (`vi-VN-HoaiMyNeural`)** để AI nói lại mượt mà.
>      - Với **Voice từ Telegram (`.ogg`)** và **Local Embedding**: Trong Phase 0 sẽ kiểm tra cài đặt `fastembed` / `sentence-transformers` và `faster-whisper` trên Python 3.14; nếu thiếu wheel, ta sẽ có fallback nhẹ (TF-IDF/BM25 + char n-gram + optional Python 3.12 venv hoặc OpenAI/Whisper-compatible local binary `whisper.cpp`).
> 3. **Bảo mật cho Telegram Bot & Lệnh từ xa Mức 2 (Scoped Local Folder Access)**:
>    - Bot chạy chế độ **Long Polling** (không cần mở port hay thuê server/domain).
>    - Bắt buộc cấu hình `TELEGRAM_ALLOWED_USER_IDS` trong `.env` để **chỉ tài khoản Telegram của chính bạn** mới nói chuyện và ra lệnh được.
>    - **Đã chốt Mức 2**: Bao gồm toàn bộ tính năng Mức 1 (trò chuyện, voice, nạp file/ảnh/URL, `/remember`, `/recall`, `/timeline`, `/remind`, `/digest`, `/status`) **cộng thêm** nhóm lệnh thao tác an toàn trong danh sách thư mục được cấp phép `ALLOWED_LOCAL_DIRS` (`/ls`, `/find_file`, `/read_doc`, `/ingest_local`, `/save_note`). Mọi đường dẫn đều được chuẩn hóa (`Path.resolve()`) và chặn path traversal để không thể truy cập ra ngoài thư mục cho phép.
> 4. **Thẩm mỹ của Animated Companion**:
>    - Đề xuất thiết kế một **Organic Ambient Companion** (hình khối hữu cơ phát sáng mượt mà có đôi mắt tối giản biết chớp/liếc theo con trỏ + vòng sóng âm phản hồi real-time từ Web Audio API, phong cách hiện đại kiểu *Apple Siri / Her / Rabbit / Linear Dark Glassmorphism*).

---

## Đã chốt Cấu hình từ Người dùng

- **Tên AI Companion**: **Tấm** (phong cách mặc định ấm áp, tinh tế, xưng hô gần gũi *"mình – bạn"*, có thể chỉnh trong `.env` / Settings sau).
- **Đàm thoại trực tiếp bằng giọng nói (Live Voice Call Mode)**: Hỗ trợ chế độ gọi thoại trực tiếp rảnh tay liên tục với **Tấm** (tự động nhận diện ngừng nói / VAD, hỗ trợ ngắt lời tự nhiên *barge-in* khi bạn nói đè lúc Tấm đang đọc, phát giọng Việt nối tiếp từng câu để giảm độ trễ, kèm hoạt ảnh sóng âm đồng bộ 60fps).
- **Phạm vi Remote Commands trên Telegram**: **Mức 2** (toàn bộ tính năng Mức 1 + tìm, đọc, tóm tắt, nạp file và tạo ghi chú Markdown trong các thư mục cục bộ được cấp phép qua `ALLOWED_LOCAL_DIRS`).
- **Mô hình suy luận**: **Gemini Hydrogen** (`effort: medium`) gọi qua **Antigravity CLI (`agy`)**.

---

## Proposed Changes

Dự án sẽ được tổ chức thành monorepo sạch sẽ ngay trong `d:\AI-SUPER-PROJECT\ai-personal-memory\`:

```text
d:\AI-SUPER-PROJECT\ai-personal-memory\
├── .env.example
├── PLAN.md
├── README.md
├── backend/
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── data/                          # Tự sinh khi chạy (gitignored)
│   │   ├── memory.db                  # SQLite + FTS5 + Embeddings blob
│   │   └── vault/                     # Lưu file tài liệu / ảnh / audio đã nạp
│   ├── scripts/
│   │   ├── verify_agy.py              # Script kiểm chứng agy CLI + Gemini Hydrogen
│   │   └── seed_demo_data.py          # Nạp dữ liệu mẫu 3 tháng đời sống cá nhân
│   ├── app/
│   │   ├── main.py                    # FastAPI app + Lifespan (Scheduler + Telegram Bot)
│   │   ├── config.py                  # Pydantic Settings (.env)
│   │   ├── db/
│   │   │   ├── database.py            # SQLite async/sync connection & schema migration
│   │   │   └── models.py              # Pydantic schemas (Memory, Entity, Edge, Document...)
│   │   ├── llm/
│   │   │   ├── agy_client.py          # Wrapper gọi agy CLI (Gemini Hydrogen, effort=medium)
│   │   │   └── prompts.py             # System prompts (Companion, Extraction, Reflection)
│   │   ├── memory/
│   │   │   ├── embeddings.py          # Local multilingual embedding + fallback
│   │   │   ├── graph_store.py         # NetworkX projection + multi-hop + time filter
│   │   │   ├── retriever.py           # Hybrid RRF (FTS5 + Vector + Graph + Time Decay)
│   │   │   ├── extractor.py           # Trích xuất Episodic/Semantic + Temporal Resolution
│   │   │   ├── consolidator.py        # Deduplication, Conflict Detection, Weekly Reflection
│   │   │   └── pii_guard.py           # Phát hiện & cảnh báo secret/password/OTP
│   │   ├── ingestion/
│   │   │   ├── pipeline.py            # Bộ điều phối nạp tài liệu đa định dạng
│   │   │   ├── parsers.py             # PDF, DOCX, MD, TXT, CSV, Chat Export, URL
│   │   │   └── media.py               # OCR ảnh / Vision + Audio STT
│   │   ├── voice/
│   │   │   ├── tts.py                 # Edge-TTS (vi-VN) stream MP3
│   │   │   └── stt.py                 # Chuyển đổi giọng nói thành văn bản (audio file / .ogg)
│   │   ├── telegram_bot/
│   │   │   ├── bot.py                 # python-telegram-bot (Long Polling + Auth Guard)
│   │   │   ├── handlers.py            # Chat, Voice, Doc/Photo upload & Remote Commands (Level 1 + 2)
│   │   │   └── local_fs_guard.py      # Path-sandbox guard cho ALLOWED_LOCAL_DIRS (Level 2)
│   │   ├── scheduler/
│   │   │   └── jobs.py                # APScheduler: Reminders & Memory Consolidation
│   │   └── api/
│   │       ├── routes_chat.py         # Chat + Voice chat endpoints
│   │       ├── routes_memory.py       # CRUD Memories, Timeline, Consolidate, Seed Demo
│   │       ├── routes_graph.py        # Knowledge Graph JSON + Time Slider snapshot
│   │       ├── routes_ingest.py       # Upload file, ingest URL, trạng thái tài liệu
│   │       └── ws.py                  # WebSocket Hub (đồng bộ real-time Web <-> Telegram)
│   └── tests/
│       ├── test_agy_client.py
│       ├── test_temporal_memory.py
│       ├── test_retriever.py
│       └── test_ingestion.py
└── frontend/
    ├── package.json
    ├── next.config.ts
    ├── src/
    │   ├── app/
    │   │   ├── layout.tsx             # Dark glassmorphism layout + Sidebar điều hướng
    │   │   ├── page.tsx               # Companion Studio (Animated Avatar + Voice + Chat)
    │   │   ├── graph/page.tsx         # Interactive Knowledge Graph + Time Slider
    │   │   ├── timeline/page.tsx      # Episodic Memory Timeline + Evolution Diff
    │   │   └── vault/page.tsx         # Knowledge Vault (Upload, URL, Demo Seed)
    │   ├── components/
    │   │   ├── CompanionOrb.tsx       # Nhân vật AI animation 60fps + Audio Waveform Reactive
    │   │   ├── ChatPanel.tsx          # Chat UI + Memory Citations + Live Recall Chips
    │   │   ├── VoiceController.tsx    # Web Speech API + Web Audio AnalyserNode + TTS Player
    │   │   ├── KnowledgeGraphCanvas.tsx # Force-directed Graph + Time Slider + Node Inspector
    │   │   ├── TimelineView.tsx       # Dòng thời gian + Badge (Active / Superseded)
    │   │   └── VaultUploader.tsx      # Drag-and-drop đa định dạng + Progress
    │   └── lib/
    │       ├── api.ts                 # Typed REST client
    │       └── ws.ts                  # WebSocket client (nhận live updates từ Telegram/BG)
```

---

### Phase 0: Kiểm chứng Môi trường & Antigravity CLI Adapter

#### [NEW] `backend/scripts/verify_agy.py`
#### [NEW] `backend/app/llm/agy_client.py`
#### [NEW] `backend/app/config.py`

Kiểm chứng trực tiếp `agy.exe` trên máy, xác nhận cú pháp cờ (`--model`, `--effort`, `-p`, `--output-format`), khả năng truyền UTF-8 tiếng Việt qua stdin/args, và xây dựng lớp `AgyCliClient` với:
- `asyncio.Semaphore(max_concurrency)` chống nghẽn tiến trình.
- Tự động tách lỗi `stderr` khỏi `stdout` JSON.
- Cơ chế `generate_structured(prompt, response_model)` đảm bảo luôn trả về Pydantic object hợp lệ (tự retry 1 lần nếu format lệch).

```python
# Minh họa giao diện cốt lõi của AgyCliClient
class AgyCliClient:
    async def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        timeout: int = 90,
    ) -> AgyResponse: ...

    async def generate_structured(
        self,
        prompt: str,
        schema_model: type[T],
        system_prompt: str | None = None,
    ) -> T: ...
```

---

### Phase 1: Lõi Cơ sở Dữ liệu & Trí nhớ Theo Thời Gian (Temporal Hybrid Memory Core)

#### [NEW] `backend/app/db/database.py`
#### [NEW] `backend/app/db/models.py`
#### [NEW] `backend/app/memory/embeddings.py`
#### [NEW] `backend/app/memory/graph_store.py`
#### [NEW] `backend/app/memory/retriever.py`
#### [NEW] `backend/app/memory/extractor.py`
#### [NEW] `backend/app/memory/consolidator.py`
#### [NEW] `backend/app/memory/pii_guard.py`

Thiết kế lược đồ dữ liệu Bi-temporal trên SQLite:

```mermaid
erDiagram
    DOCUMENTS ||--o{ MEMORIES : "sources"
    MEMORIES ||--o{ MEMORY_ENTITIES : "mentions"
    ENTITIES ||--o{ MEMORY_ENTITIES : "linked_in"
    ENTITIES ||--o{ RELATIONS : "source_entity"
    ENTITIES ||--o{ RELATIONS : "target_entity"
    MEMORIES ||--o{ RELATIONS : "evidenced_by"

    DOCUMENTS {
        text id PK
        text title
        text source_type "chat | telegram | pdf | docx | md | csv | url | image"
        text raw_path
        text summary
        datetime created_at
    }
    MEMORIES {
        text id PK
        text content
        text memory_type "episodic | semantic | preference | decision | goal"
        text document_id FK
        datetime occurred_at "Thoi diem xay ra thuc te"
        datetime ingested_at "Thoi diem AI ghi nhan"
        datetime valid_from
        datetime valid_until "Null neu dang con hieu luc"
        text superseded_by_id "Tro toi ky uc moi hon"
        real importance "0.0 -> 1.0"
        real retention_score "Tang khi duoc truy xuat"
        integer access_count
        blob embedding
    }
    ENTITIES {
        text id PK
        text name
        text entity_type "person | project | topic | place | org | preference | goal"
        text description
        datetime first_seen_at
        datetime last_seen_at
    }
    RELATIONS {
        text id PK
        text source_entity_id FK
        text target_entity_id FK
        text relation_type "WORKS_ON | PREFERS | MET_WITH | DECIDED | SUPERSEDES"
        text memory_id FK
        real weight
        datetime valid_from
        datetime valid_until
    }
```

**Thuật toán Truy xuất Đa tầng (Hybrid Temporal Scoring)**:
$$\text{Score}(m, q, t) = 0.40 \cdot S_{\text{vector}}(m, q) + 0.25 \cdot S_{\text{bm25}}(m, q) + 0.20 \cdot S_{\text{graph}}(m, q) + 0.15 \cdot S_{\text{temporal}}(m, t)$$
Trong đó:
- $S_{\text{vector}}$: Cosine similarity trên embedding đa ngôn ngữ.
- $S_{\text{bm25}}$: SQLite FTS5 match cực chính xác với tên riêng tiếng Việt, ngày tháng, mã dự án.
- $S_{\text{graph}}$: 1–2 hop traversal từ các thực thể xuất hiện trong câu hỏi (giúp trả lời câu hỏi suy luận bắc cầu như *"Bạn của tôi làm ở công ty X từng gợi ý sách gì?"*).
- $S_{\text{temporal}}$: Kết hợp hệ số suy giảm theo thời gian (Ebbinghaus decay), `importance`, và bộ lọc khoảng thời gian (nếu người dùng hỏi *"tháng trước"*, *"tuần qua"*, *"hôm qua"* -> ưu tiên tuyệt đối theo `occurred_at`!).

---

### Phase 2: Pipeline Nạp Tri thức Đa nguồn & Bộ dữ liệu Demo

#### [NEW] `backend/app/ingestion/parsers.py`
#### [NEW] `backend/app/ingestion/media.py`
#### [NEW] `backend/app/ingestion/pipeline.py`
#### [NEW] `backend/scripts/seed_demo_data.py`

- **Bộ đọc tài liệu (Parsers)**:
  - `.pdf` (`pypdf` / `pymupdf`)
  - `.docx` (`python-docx`)
  - `.md` / `.txt` (tự nhận diện frontmatter ngày tháng nếu từ Obsidian)
  - `.csv` / `.xlsx` (`openpyxl` / stdlib `csv` -> sinh tóm tắt bảng + dòng quan trọng)
  - `URL` (`httpx` + `trafilatura` / `beautifulsoup4` -> lọc nội dung bài viết sạch)
  - `Chat Export` (parser mẫu cho JSON/TXT export Telegram & Zalo)
  - `Image` (trích xuất thông tin/text để lập chỉ mục)
- **Chunking & Semantic Extraction**: Chia đoạn thông minh có overlap, chạy `PiiGuard` lọc thông tin nhạy cảm, sau đó dùng `AgyCliClient` trích xuất các đơn vị ký ức + thực thể + quan hệ + mốc thời gian.
- **Demo Seeder**: Nạp nhanh 3 tháng lịch sử mẫu có sẵn liên kết phong phú và các tình huống thay đổi quan điểm theo thời gian.

---

### Phase 3: Backend FastAPI, WebSocket Hub, Voice (STT/TTS) & Scheduler

#### [NEW] `backend/app/main.py`
#### [NEW] `backend/app/api/routes_chat.py`
#### [NEW] `backend/app/api/routes_memory.py`
#### [NEW] `backend/app/api/routes_graph.py`
#### [NEW] `backend/app/api/routes_ingest.py`
#### [NEW] `backend/app/api/ws.py`
#### [NEW] `backend/app/voice/tts.py`
#### [NEW] `backend/app/voice/stt.py`
#### [NEW] `backend/app/scheduler/jobs.py`

- **REST + WebSocket Endpoints**:
  - `POST /api/chat` — Fast Path trả lời kèm `citations` + kích hoạt Background Memory Extraction.
  - `POST /api/voice/tts` — Sinh giọng đọc tiếng Việt mượt mà bằng `edge-tts` (`vi-VN-HoaiMyNeural`), hỗ trợ cắt phát theo từng câu (*sentence-level chunking*) để bắt đầu phát âm thanh gần như tức thì trong chế độ đàm thoại trực tiếp.
  - `POST /api/voice/stt` — Nhận audio blob (Web fallback hoặc Telegram `.ogg`) và phiên âm.
  - `WS /ws/voice` *(Live Voice Session)* — Phiên đàm thoại thoại trực tiếp hai chiều: nhận transcript từng lượt từ VAD, stream từng câu trả lời + audio chunk về trình duyệt và hỗ trợ tín hiệu `interrupt` (barge-in) để hủy ngay lượt nói cũ khi người dùng ngắt lời.
  - `GET /api/graph?as_of=<ISO_DATE>` — Trả về toàn bộ nodes/edges tính tới thời điểm `as_of` để phục vụ **Time Slider**!
  - `GET /api/memories/timeline` — Dòng thời gian ký ức, lọc theo loại, ngày, trạng thái (`active` / `superseded`).
  - `POST /api/memories/consolidate` — Chạy chu trình hợp nhất ký ức & sinh **Reflection Insight**.
  - `POST /api/ingest/file` & `POST /api/ingest/url` — Nạp tri thức mới.
  - `POST /api/demo/seed` & `POST /api/demo/reset` — Quản lý dữ liệu demo trực tiếp từ UI.
  - `WS /ws/events` — Đẩy sự kiện real-time (`companion_state`, `memory_created`, `telegram_message`, `reminder_fired`) xuống Web UI.

---

### Phase 4: Telegram Bot — Trò chuyện & Điều khiển Từ xa (Remote Commands)

#### [NEW] `backend/app/telegram_bot/bot.py`
#### [NEW] `backend/app/telegram_bot/handlers.py`
#### [NEW] `backend/app/telegram_bot/local_fs_guard.py`

Tích hợp chạy song song trong lifespan của FastAPI (chỉ kích hoạt khi `TELEGRAM_BOT_TOKEN` được cấu hình):
- **Middleware xác thực**: Chỉ phản hồi các `user_id` trong `TELEGRAM_ALLOWED_USER_IDS`.
- **Giao tiếp tự nhiên (Mức 1)**:
  - Nhắn tin văn bản -> dùng chung `MemoryEngine` + `AgyCliClient` -> đồng bộ hiển thị ngay trên Web UI qua WebSocket.
  - Gửi **Voice Note** -> tự động phiên âm, trả lời (tùy chọn trả lại bằng tin nhắn thoại TTS!).
  - Gửi **File (`.pdf`, `.docx`, `.md`, `.txt`, `.csv`) / Ảnh / URL** -> tự động nạp vào Knowledge Vault và báo số ký ức/thực thể vừa học được.
- **Lệnh Trí nhớ & Nhắc việc (Mức 1)**:
  - `/start`, `/help` — Giới thiệu & hướng dẫn lệnh.
  - `/remember <nội dung>` — Lưu ngay một ký ức quan trọng (importance = 0.95).
  - `/recall <câu hỏi>` — Tra cứu nhanh tri thức kèm trích dẫn thời gian & nguồn.
  - `/timeline [số_ngày]` — Tóm tắt dòng thời gian ký ức gần đây.
  - `/remind <thời_gian> <nội_dung>` — Đặt nhắc nhở tự nhiên (VD: `/remind 20m Kiểm tra bài nộp` hoặc `/remind 21:00 Ôn tập AI`), khi tới giờ bot chủ động nhắn Telegram & hiện thông báo trên Web.
  - `/digest` — Sinh bản tổng hợp suy ngẫm & các chủ đề nổi bật tuần qua.
  - `/status` — Thống kê bộ não (tổng ký ức, thực thể, liên kết, trạng thái `agy` CLI).
- **Lệnh Thao tác Thư mục Cá nhân Được cấp phép (Mức 2 — bảo vệ bởi `local_fs_guard.py`)**:
  - `/ls [thư_mục]` — Liệt kê file trong các thư mục thuộc `ALLOWED_LOCAL_DIRS`.
  - `/find_file <từ_khóa>` — Tìm nhanh tài liệu theo tên trong vùng thư mục cho phép.
  - `/read_doc <đường_dẫn>` — Đọc và nhờ **Tấm** tóm tắt nội dung file (`.md`, `.txt`, `.pdf`, `.docx`, `.csv`) trực tiếp từ máy tính gửi về Telegram.
  - `/ingest_local <đường_dẫn>` — Nạp trực tiếp một tài liệu trên máy tính vào bộ nhớ & Knowledge Graph của **Tấm**.
  - `/save_note <tên_file> | <nội_dung>` — Tạo hoặc ghi thêm ghi chú Markdown (`.md`) vào thư mục ghi chú cá nhân đã cấp phép.

---

### Phase 5: Frontend Web App — Animated Companion, Voice, Graph & Timeline

#### [NEW] `frontend/` (Next.js App Router + TypeScript + Tailwind CSS + Framer Motion)

Xây dựng 4 màn hình tinh tế, mượt mà với phong cách Dark Glassmorphism hiện đại:

1. **Companion Studio (`/`)**:
   - **Animated Companion Orb (`CompanionOrb.tsx`)**: Vẽ bằng SVG/Canvas + Framer Motion (60fps, siêu nhẹ) có hiệu ứng thở (`idle`), đôi mắt tối giản biểu cảm, vòng sóng âm biến thiên trực tiếp theo `AnalyserNode` của Microphone (`listening`) và Audio Player (`speaking`), hiệu ứng hạt sáng xoay khi truy xuất ký ức (`recalling`), và hiệu ứng lấp lánh (`happy`) khi ghi nhớ kiến thức mới.
   - **Live Direct Voice Call & Chat (`VoiceController.tsx`, `ChatPanel.tsx`)**:
     - **Chế độ Đàm thoại Trực tiếp ("Gọi Tấm" / Live Call)**: 1 nút bấm bật chế độ nói chuyện liên tục rảnh tay — dùng **VAD (Voice Activity Detection)** tự phát hiện lúc bạn ngừng nói (~1.2s) để gửi ngay, tự động nghe lại sau khi Tấm trả lời xong, và hỗ trợ **Barge-in (ngắt lời tự nhiên)** bằng cách dừng ngay giọng Tấm khi bạn cất tiếng nói mới.
     - **Chế độ Push-to-Talk & Chat văn bản**: Linh hoạt chuyển đổi sang nhắn tin hoặc nhấn giữ mic bất cứ lúc nào; tự động hiển thị phụ đề trực tiếp (live transcript), thẻ **Memory Citations** và khung **Live Recalled Memories** bên cạnh.
   - **Telegram Sync Indicator**: Khi bạn nhắn từ điện thoại qua Telegram, cuộc trò chuyện và ký ức mới cũng hiện live ngay trên màn hình Web!
2. **Knowledge Graph Explorer (`/graph`)**:
   - Đồ thị lực tương tác (`react-force-graph-2d` hoặc `cytoscape`) tô màu theo loại thực thể (`Person`, `Project`, `Topic`, `Goal`, `Decision`).
   - **Temporal Time Slider**: Thanh trượt thời gian ở cạnh dưới — kéo từ tháng 1 đến hiện tại để xem tri thức sinh sôi và liên kết theo thời gian; nút Play để chạy animation quá trình hình thành bộ não!
   - Bấm vào bất kỳ node hoặc cạnh nào để xem toàn bộ ký ức gốc chứng minh cho liên kết đó (kể cả các sự thật cũ đã bị thay thế).
3. **Memory Timeline (`/timeline`)**:
   - Trình bày ký ức theo trục thời gian dọc, có bộ lọc theo loại ký ức, thanh tìm kiếm Hybrid, nhãn trạng thái `Active` vs `Superseded` (hiển thị rõ sự thật nào đã thay thế sự thật nào), nút chỉnh sửa/xóa ký ức và nút **"Run Sleep Consolidation"** để kích hoạt AI tự tổng hợp Reflection.
4. **Knowledge Vault (`/vault`)**:
   - Khu vực kéo-thả tài liệu đa định dạng, ô dán URL bài viết, danh sách tài liệu đã nạp kèm số lượng ký ức trích xuất được, và thanh công cụ **"Nạp bộ dữ liệu Demo 3 tháng"** để sẵn sàng trình diễn trong 1 click.

---

## Verification Plan

### Automated Tests

Sau khi hoàn thiện từng phase, chạy bộ kiểm thử tự động trong thư mục `backend/`:

```powershell
# 1. Kiểm chứng agy CLI với Gemini Hydrogen (effort=medium)
python backend/scripts/verify_agy.py

# 2. Chạy unit & integration tests (mock AgyCliClient cho test nhanh, deterministic)
pytest backend/tests -v

# 3. Kiểm tra build TypeScript & Next.js production frontend
cd frontend; npm run build
```

Các test case trọng tâm:
- `test_agy_client.py`: Kiểm tra tạo command đúng cờ (`--model gemini-4-hydrogen --effort medium`), xử lý Unicode tiếng Việt, parse JSON structured output và cơ chế timeout/retry.
- `test_temporal_memory.py`: Kiểm tra Bi-temporal evolution — nạp 2 thông tin mâu thuẫn ở 2 mốc thời gian khác nhau -> xác nhận thông tin cũ được đóng `valid_until` và liên kết `SUPERSEDES` tới thông tin mới; truy vấn theo mốc thời gian cũ vẫn lấy đúng lịch sử quá khứ.
- `test_retriever.py`: Kiểm tra Hybrid RRF (FTS5 + Vector + Graph 2-hop + Temporal filter) trả về đúng ký ức mục tiêu trong Top-3.
- `test_ingestion.py`: Kiểm tra parse `.md`, `.txt`, `.pdf`, `.csv` và `PiiGuard` phát hiện chuỗi giống API key/mật khẩu.

### Manual Verification & Kịch bản Demo Trình diễn (5 Phút)

1. **Khởi chạy toàn hệ thống**: Chạy Backend FastAPI (`uvicorn`) + Frontend Next.js (`npm run dev`), kiểm tra Companion hiện ở trạng thái `idle` thở nhẹ nhàng.
2. **Demo Nạp tri thức & Dữ liệu theo thời gian**:
   - Bấm **"Seed 3-Month Demo"** trong Knowledge Vault (hoặc kéo-thả 1 file `.pdf` / `.md` thật).
   - Sang **Knowledge Graph**, kéo **Time Slider** từ tháng 1 -> tháng 3 để quan sát đồ thị tri thức lớn lên theo thời gian.
3. **Demo Đàm thoại Trực tiếp bằng Giọng nói ("Gọi Tấm") & Ghi nhớ mới**:
   - Bấm nút **"Gọi Tấm" (Live Call)** trên Web, nói tự nhiên bằng tiếng Việt (không cần giữ nút): *"Hôm nay mình quyết định đổi lịch tập gym sang 6 giờ sáng và sẽ dùng Next.js cho đồ án AI Personal Memory."*
   - Quan sát Tấm tự phát hiện ngừng nói -> chuyển animation `listening` (sóng âm theo giọng) -> `recalling` -> `speaking` (đọc lại từng câu bằng giọng Việt tự nhiên) -> `happy` (hiện Toast đã lưu ký ức mới + cập nhật Graph). Thử ngắt lời giữa chừng để kiểm chứng cơ chế **barge-in** dừng đọc và nghe lại ngay lập tức.
4. **Demo Khai thác Trí nhớ Theo Thời Gian (Temporal Reasoning)**:
   - Hỏi: *"Trước đây mình từng định dùng cơ sở dữ liệu gì cho đồ án, và sau đó vì sao mình đổi?"*
   - Xác minh AI trả lời chính xác cả quyết định cũ lẫn quyết định mới kèm **Memory Citations** có ngày tháng cụ thể.
5. **Demo Telegram Remote Bot & Đồng bộ Live**:
   - Mở Telegram trên điện thoại, nhắn `/recall lịch tập gym của tôi` -> Bot trả lời chính xác "6 giờ sáng" vừa nói trên Web!
   - Nhắn `/remind 1m Kiểm tra demo hoàn tất` và gửi 1 ghi chú hoặc file PDF qua Telegram -> Quan sát Web UI tự động hiện ký ức mới qua WebSocket và nhận tin nhắn nhắc nhở sau 1 phút.
