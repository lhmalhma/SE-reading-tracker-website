# Outline thiết kế & xây dựng website "Shelfwise – Digital Library and Reading Tracker"

> Mini-project Problem 1.5 (100 điểm) – Software Engineering MAMA22IU21
> Ngôn ngữ: Python (OOP) · Framework: Flask · CSDL: SQLite (SQLAlchemy ORM) · API ngoài: Open Library + Google Books

Tài liệu này giải thích **website được thiết kế như thế nào, vì sao chọn như vậy**, và **từng yêu cầu của đề bài được đáp ứng ở đâu trong code**. Mỗi phần đều chỉ ra kiến thức lấy từ lecture (Ch1–Ch8) và các bài lab (L1–L8) đã học. Có thể dùng trực tiếp làm khung cho report D1 (dưới 10 trang A4).

---

## 0. Đề bài yêu cầu gì? (phân tích đề)

| Đề bài nói | Ý nghĩa cụ thể | Ta làm gì |
|---|---|---|
| "managing personal book collections" | Mỗi người có kho sách riêng | Đăng nhập, mỗi account một thư viện riêng trong DB |
| "tracking reading progress" | Theo dõi đang đọc tới đâu | Trạng thái đọc + số trang + nhật ký phiên đọc |
| "discovering books using metadata from an external API" | Lấy thông tin sách từ Internet | Open Library + Google Books REST API, trang Discover |
| Key features: catalog, search, reading status, ratings, reading statistics | 5 chức năng chính | Có đủ 5 (bảng ở mục 9) |
| SE focus: REST API integration | Gọi API đúng cách | Lớp `MetadataProvider`, `HttpClient`, `MetadataService` |
| SE focus: data normalization | Chuẩn hoá dữ liệu từ nhiều nguồn khác nhau | `BookMetadata`, `Normalizer`, chuẩn hoá CSV tiếng Việt |
| SE focus: search | Tìm kiếm tốt | Tìm không dấu, nhiều từ, lọc, sắp xếp |
| SE focus: error handling | Xử lý lỗi có ý nghĩa | Cây exception, timeout/retry, fallback, circuit breaker, thông báo thân thiện |

Ngoài ra yêu cầu riêng của nhóm: giao diện tiếng Anh, theme xanh teal đậm + vàng giống ảnh mẫu, màn hình login (email/SĐT, password, quên mật khẩu), mỗi account một homepage, CRUD (add/search/update/delete), dữ liệu mẫu account **Minh Anh** từ file CSV, có ảnh bìa thật lấy từ Internet, tập trung **phân tích cá nhân hoá**.

---

## 1. Quy trình phát triển (Ch2 – Software Processes, Ch3 – Agile)

**Chọn mô hình:** *Incremental development* kết hợp tinh thần *Agile/Scrum* (Ch2 slide "Incremental development", Ch3 "Scrum – Sprint cycle").

**Vì sao?** Nhóm 3 người, thời gian 6 tuần, yêu cầu có thể thay đổi (VD thêm phân tích cá nhân) → waterfall cứng nhắc không phù hợp (Ch2 "Waterfall model problems"). Incremental cho ra bản chạy được sớm, demo được sau mỗi vòng.

| Tuần (theo timeline đề) | Increment / Sprint | Sản phẩm |
|---|---|---|
| 1 – Requirements | User stories, FR/NFR | Mục 2 của tài liệu này |
| 2 – Design | Use case, class, sequence, state diagram; DB schema; wireframe theo ảnh mẫu; API spec | Mục 3–5 |
| 3 – Core | Login, model, CRUD sách, tìm kiếm | `models.py`, `library_service.py`, `routes/books.py` |
| 4 – Integration | Open Library/Google Books, import CSV, thống kê | `services/metadata/*`, `statistics.py` |
| 5 – Testing | 47 test tự động, sửa lỗi, CSRF, hash mật khẩu | `tests/` |
| 6 – Deploy & demo | README, seed dữ liệu demo, slide | `README.md`, `seed.py` |

Thực hành XP (Ch3): **test-first** cho phần logic (state machine, search), **refactoring** (tách `LibraryService` khỏi route), **small releases**.

---

## 2. Requirements Engineering (Ch4)

### 2.1 User stories (Ch3 "Requirements scenarios", Ch4 "Scenarios")

1. *As a reader*, I want to sign in with my email **or phone number** so that only I can see my library.
2. *As a reader who forgot the password*, I want a reset link so I can get back into my account.
3. *As a reader*, I want to **add** a book by typing a title and let the app **auto-fill** author, pages, cover from the Internet.
4. *As a reader*, I want to **search** my books by title/author/keyword, even **without Vietnamese accents** ("tu duy" → "Tư duy nhanh và chậm").
5. *As a reader*, I want to **update** a book and move it between *Want to read → Reading → Finished*.
6. *As a reader*, I want to **delete** a book I no longer own.
7. *As a reader*, I want to log "today I'm on page 172, read 30 minutes" and see my **progress %** and **estimated finish date**.
8. *As a reader*, I want to **rate** (1–5★) and review finished books.
9. *As a reader*, I want **statistics**: yearly goal, streak, pages per month, favourite subjects, languages, ratings.
10. *As a reader*, I want to **discover** new books similar to what I like.
11. *As a book owner*, I want to know **who borrowed which book** and which loans are overdue.
12. *As a reader*, I want to **import** my existing spreadsheet of books.

### 2.2 Functional requirements (FR)

| ID | Yêu cầu | Nơi hiện thực |
|---|---|---|
| FR1 | Đăng ký, đăng nhập bằng email hoặc SĐT, đăng xuất, quên/đặt lại mật khẩu | `services/auth_service.py`, `routes/auth.py`, `templates/auth/*` |
| FR2 | Mỗi user chỉ thấy sách của mình | `LibraryService` luôn lọc `user_id`; test `test_users_cannot_see_each_others_books` |
| FR3 | Thêm sách (form + autofill từ API) | `LibraryService.add`, `/books/new`, `static/js/app.js` |
| FR4 | Tìm kiếm + lọc (trạng thái, chủ đề, ngôn ngữ, yêu thích) + sắp xếp | `LibraryService.search`, `/library` |
| FR5 | Cập nhật thông tin, trạng thái, tiến độ, đánh giá | `LibraryService.update / change_status / log_progress / rate` |
| FR6 | Xoá sách (có xác nhận) | `LibraryService.delete`, `/books/<id>/delete` |
| FR7 | Lấy metadata + ảnh bìa từ API ngoài, có cache | `services/metadata/*` |
| FR8 | Thống kê đọc cá nhân | `services/statistics.py`, `/stats`, widget ở `/home` |
| FR9 | Khám phá sách mới + gợi ý theo sở thích | `routes/discover.py` |
| FR10 | Quản lý cho mượn sách | `LendingRecord`, `/lending` |
| FR11 | Import CSV | `services/csv_importer.py`, `/import` |
| FR12 | REST API JSON | `routes/api.py` |

### 2.3 Non-functional requirements (NFR) (Ch4 "Types of non-functional requirement")

| Loại | Yêu cầu đo được (Ch4 "Metrics for specifying NFR") | Cách đáp ứng |
|---|---|---|
| Security | Mật khẩu không lưu dạng rõ; chống CSRF; không lộ account nào tồn tại | `werkzeug` PBKDF2 hash; CSRF token mỗi form; cùng 1 thông báo lỗi login |
| Reliability | Trang không bao giờ "crash" khi API ngoài lỗi | Bắt `MetadataProviderError`, fallback, thông báo thân thiện |
| Performance | API ngoài: timeout 8s; lần sau đọc từ cache < 50ms | `HttpClient(timeout)`, bảng `ApiCache` TTL 30 ngày, ảnh bìa lưu local |
| Usability | Tìm không dấu; responsive; flash message rõ ràng | `normalize_for_search`, CSS media query |
| Maintainability | Thêm API mới không sửa code cũ | Abstract class `MetadataProvider` (Open/Closed) |
| Portability | Chạy Windows/macOS/Linux, chỉ cần Python | SQLite file, `requirements.txt` |

### 2.4 Domain requirement đặc biệt: dữ liệu tiếng Việt
File CSV gốc bị lưu sai bảng mã (Windows-1258), nhiều chữ có dấu thành `?` (VD "Ti?ng Vi?t"). Đây là **mất dữ liệu**, không giải mã ngược được → nhóm lập **bảng sửa lỗi** (`vietnamese_repair.py`) và tạo file sạch `data/minh_anh_books.csv` (UTF-8). Importer tự **dò encoding** (utf-8-sig → cp1258 → latin-1) và **bỏ 44 dòng trống**.

---

## 3. System Modeling (Ch5)

### 3.1 Context model (Ch5 "Context models")

```
            +------------------+        HTTPS/JSON        +----------------------+
  Reader -->|  Shelfwise web   |------------------------->| Open Library API     |
 (browser)  |  (Flask server)  |------------------------->| Google Books API     |
            +--------+---------+                          +----------------------+
                     |  SQL
              +------v------+
              | SQLite DB   |
              +-------------+
```

### 3.2 Use case diagram (Ch5 "Use case modeling")

```
Actor: Reader
  ├─ Sign up / Sign in (email or phone) / Reset password
  ├─ Manage books: Add ─(include)→ Lookup metadata (actor phụ: Book APIs)
  │                Search / Filter, Update, Delete, Import CSV
  ├─ Track reading: Change status, Log progress, Rate & review
  ├─ View statistics & insights
  ├─ Discover books ─(include)→ Search Book APIs
  └─ Manage lending: Lend, Mark returned
Actor phụ: Open Library, Google Books
```

**Mô tả dạng bảng một use case (theo mẫu Ch5 "Tabular description"):**

| Use case | Log reading progress |
|---|---|
| Actor | Reader |
| Mô tả | Người đọc nhập trang hiện tại (và số phút) cho một cuốn sách |
| Dữ liệu | book_id, current_page, minutes, note |
| Kích hoạt | Nút "Log" ở Home hoặc "Log session" ở trang chi tiết |
| Kết quả | Cập nhật current_page, tạo ReadingSession, tự chuyển trạng thái (Want→Reading, Reading→Finished khi đủ trang) |
| Ngoại lệ | Trang > tổng số trang → ValidationError "This book only has N pages." |

### 3.3 Class diagram (Ch5 "Class diagrams", "Generalization")

```
                 <<abstract>> MetadataProvider
                 + search(title, author)  + search_free_text(q)
                    ▲                         ▲
       OpenLibraryProvider          GoogleBooksProvider        (generalization / polymorphism)

MetadataService ◇── providers: List[MetadataProvider]
                ◇── cache: MetadataCache        ── uses ──> HttpClient
                + lookup() + discover() + enrich(book)

User 1 ────── * Book 1 ────── * ReadingSession
                    1 ────── * LendingRecord
User 1 ────── * PasswordResetToken          ApiCache (độc lập)

LibraryService(user)  : add, get, search, update, change_status, log_progress, rate, delete, lend, return_book
ReadingStatistics(user): goal, streaks, pace, pages_per_month, heatmap, category_breakdown, reader_profile, insights
AuthService           : register, authenticate, create_reset_token, reset_password
CsvBookImporter(user) : decode, map_headers, import_bytes
ReadingStateMachine   : can_change, change
AppError ◁─ ValidationError ◁─ InvalidTransitionError
         ◁─ NotFoundError, AuthError, MetadataProviderError
```

### 3.4 Sequence diagram – Thêm sách và lấy ảnh bìa (Ch5 "Sequence diagrams")

```
Reader      BooksController    LibraryService   MetadataService   ApiCache   OpenLibrary   GoogleBooks
  | POST /books/new |                 |                |             |            |             |
  |---------------->| add(form) ----->| validate, save |             |            |             |
  |                 | enrich(book) ---------------------->| get(key) ->| miss       |             |
  |                 |                 |                |------------------------->| search      |
  |                 |                 |                |<-------- JSON (hoặc lỗi) |             |
  |                 |                 |                | nếu lỗi: ----------------------------->| search
  |                 |                 |                | normalize → BookMetadata, chọn match tốt nhất
  |                 |                 |                | put(cache), tải ảnh bìa về static/covers
  |<--- redirect trang chi tiết + flash "Added ..." ----|             |            |             |
```

### 3.5 State diagram – Trạng thái đọc (Ch5 "State machine models")

```
 [Want to read] --start/log page>0--> [Reading] --page = total / finish--> [Finished]
       ^   \                            |   ^                                 |
       |    \--------abandon------------+   +-------------- re-read ----------+
       |                                v
       +------------ shelve ------- [Paused/Abandoned]
```
Chuyển trạng thái **không hợp lệ** (VD Finished → Abandoned) bị chặn bởi `ReadingStateMachine` và báo lỗi `InvalidTransitionError`.

---

## 4. Architectural Design (Ch6)

**Pattern chính: MVC + Layered architecture** (Ch6 "Web application architecture using the MVC pattern", "Layered architecture").

```
┌──────────────────────────────────────────────────────────────┐
│ Presentation (View + Controller)                             │
│   templates/*.html (Jinja2)   routes/*.py (Flask Blueprints) │
├──────────────────────────────────────────────────────────────┤
│ Business logic (Model – domain & services)                   │
│   LibraryService, ReadingStatistics, AuthService,            │
│   CsvBookImporter, ReadingStateMachine                       │
├──────────────────────────────────────────────────────────────┤
│ Integration                                                  │
│   MetadataService → OpenLibraryProvider / GoogleBooksProvider│
│   HttpClient (timeout, retry)                                │
├──────────────────────────────────────────────────────────────┤
│ Persistence: SQLAlchemy models → SQLite (instance/library.db)│
└──────────────────────────────────────────────────────────────┘
```

**Vì sao chọn?** Mỗi tầng chỉ gọi tầng dưới → dễ thay thế (VD đổi SQLite sang PostgreSQL chỉ sửa `DATABASE_URL`), dễ test (service test không cần trình duyệt). Kiến trúc này giống ví dụ **LIBSYS** trong Ch6 (một hệ thống thư viện phân tầng). Ngoài ra có **Client–server** (trình duyệt ↔ Flask) và **Repository** (DB dùng chung cho mọi thành phần) – Ch6.

Hai "cửa" vào cùng một logic: **web pages** (`routes/books.py`) và **REST API JSON** (`routes/api.py`) → cùng gọi `LibraryService`, không lặp code.

---

## 5. Design & Implementation (Ch7) – OOP và design patterns

### 5.1 Các nguyên lý OOP (Lab 5, 6, 7)

| Khái niệm (lab) | Trong project | Giải thích |
|---|---|---|
| Class & object, `__init__`, `self` (Lab 5) | `Book`, `User`, `LibraryService(user)`… | Mỗi service được tạo cho **một user** → tự động cô lập dữ liệu |
| Inheritance & `super()` (Lab 5) | `OpenLibraryProvider(MetadataProvider)`, `GoogleBooksProvider.__init__` gọi `super().__init__(http)`; `ValidationError(AppError)`; `TestConfig(Config)` | Tái sử dụng thuộc tính/hàm của lớp cha |
| Encapsulation – public/_protected/__private (Lab 6) | `User._password_hash` chỉ được đọc/ghi qua `set_password()` / `check_password()` | Không ai có thể gán mật khẩu rõ vào DB |
| Polymorphism (Lab 6 – Car/Boat/Plane `move()`) | `MetadataService` gọi `provider.search(...)` cho mọi provider mà không cần biết là Open Library hay Google | Giống `for x in (car, boat, plane): x.move()` |
| Property (Lab 5) | `Book.progress_percent`, `Book.cover_src`, `User.initials` | Giá trị tính toán, dùng như thuộc tính |
| Abstract class | `MetadataProvider(ABC)` với `@abstractmethod` | Ép mọi API mới phải có `search()` |
| Course management: add/display/search/delete/update + xử lý lỗi (Lab 7) | `LibraryService` = phiên bản "thật" của class `Course` | Lab 7 dùng list trong RAM; ở đây dùng DB, có validate, báo lỗi rõ ràng |
| List, dict, set, tuple (Lab 2, 4) | `Counter`, `defaultdict` trong thống kê; `set` để phát hiện trùng khi import; tuple `(name, count)` cho biểu đồ | |
| numpy/matplotlib (Lab 3) – vẽ biểu đồ | Biểu đồ cột, donut, heatmap vẽ bằng CSS/HTML phía server | Không cần thư viện JS, chạy offline |

### 5.2 Design patterns (Ch7 "Design patterns")

| Pattern | Ở đâu | Vấn đề nó giải quyết |
|---|---|---|
| **Strategy / Polymorphism** | `MetadataProvider` + 2 lớp con | Đổi/thêm nguồn API không sửa code cũ |
| **Facade** | `MetadataService` | Route chỉ cần gọi `enrich(book)`; mọi thứ phức tạp (cache, fallback, chọn kết quả, tải ảnh) giấu bên trong |
| **Chain of responsibility / Fallback** | `lookup()` thử nhiều câu truy vấn × nhiều provider | Open Library không có → thử Google Books |
| **Cache-aside** | `MetadataCache` (bảng `ApiCache`) | Tránh quota/rate-limit, chạy được khi mất mạng |
| **Circuit breaker** | `MetadataService._down_until` | API sập → bỏ qua 120s thay vì bắt mọi request chờ timeout |
| **State machine** | `ReadingStateMachine` | Giữ dữ liệu trạng thái nhất quán |
| **Application factory** | `create_app(config_class)` | Tạo app riêng cho test (DB trong RAM) |
| **Template method/Data mapper** | `_parse()` của mỗi provider đổi JSON → `BookMetadata` | Chuẩn hoá dữ liệu |
| **Observer-like (event)** | `log_progress` tự cập nhật trạng thái + ngày bắt đầu/kết thúc khi trang thay đổi | |

### 5.3 REST API integration – chi tiết (trọng tâm SE của đề)

1. **Open Library Search API** `GET https://openlibrary.org/search.json?title=..&author=..&fields=..` – miễn phí, không cần key. Ảnh bìa: `https://covers.openlibrary.org/b/id/{cover_i}-L.jpg`.
2. **Google Books API** `GET https://www.googleapis.com/books/v1/volumes?q=intitle:".." inauthor:".."` – fallback; có thể thêm `GOOGLE_BOOKS_API_KEY`.
3. `HttpClient.get_json()` – **timeout 8s**, **retry 2 lần với exponential back-off** (0.5s, 1s) khi gặp 429/5xx/timeout; mọi lỗi mạng/JSON hỏng được đổi thành `MetadataProviderError` (không để exception thô của `requests` lọt lên giao diện).
4. **Chọn kết quả tốt nhất** – `MetadataService.score()`: độ giống tiêu đề (Jaccard trên từ đã chuẩn hoá) + thưởng nếu trùng họ tác giả + thưởng nhẹ nếu có ảnh bìa; dưới ngưỡng 0.34 → coi là *not found* (tránh gắn nhầm bìa).
5. **Sách tiếng Việt**: API hầu như không có bản dịch → cột `Search hint` (VD *Rừng Na-uy → Norwegian Wood|Murakami*) và tự tách tên tiếng Anh trong ngoặc ("Tư duy nhanh và chậm (Thinking Fast and Slow)").
6. **Cache 2 lớp**: JSON đã chuẩn hoá lưu trong bảng `ApiCache` (TTL 30 ngày) + file ảnh bìa lưu trong `app/static/covers/` → lần sau mở web không cần Internet.
7. Phân biệt 3 kết quả: `ok`, `not_found` (API trả lời nhưng không khớp), `error` (API không truy cập được) → giao diện báo đúng nguyên nhân.

### 5.4 Data normalization – chi tiết

| Vấn đề | Cách chuẩn hoá | Code |
|---|---|---|
| Mỗi API trả JSON khác nhau | Đổi về một dataclass `BookMetadata` | `base.py` |
| Năm: "2011-10-25", 1987, "c1999" | Regex lấy năm 4 chữ số | `Normalizer.year` |
| ISBN có gạch, nhiều loại | Bỏ ký tự lạ, ưu tiên ISBN-13 | `Normalizer.isbn` |
| Mã ngôn ngữ "eng", "vi" | Đổi thành "English", "Tiếng Việt" | `Normalizer.language` |
| Mô tả có thẻ HTML | Xoá tag | `Normalizer.text` |
| Ảnh http:// | Ép https, bỏ hiệu ứng "curl" | `Normalizer.https` |
| CSV: encoding lạ, header tiếng Việt/Anh, dòng trống, khoảng trắng thừa, nhiều tác giả 1 ô, ngày dạng m/d/Y | Dò encoding, map header bằng alias không dấu, bỏ dòng trống, gộp khoảng trắng, `split_authors`, parse ngày nhiều định dạng | `csv_importer.py`, `text.py` |
| Tìm kiếm tiếng Việt | Cột `search_text` = tiêu đề + tác giả + từ khoá… đã bỏ dấu, viết thường | `Book.rebuild_search_text` |

### 5.5 Search – chi tiết
* Bỏ dấu tiếng Việt (kể cả "đ"), viết thường, bỏ ký tự đặc biệt → so khớp `LIKE` trên cột `search_text`.
* Nhiều từ = **AND** (mỗi từ phải xuất hiện): "murakami rung" → *Rừng Na-uy*.
* Lọc theo trạng thái, chủ đề, ngôn ngữ, yêu thích; sắp xếp theo mới thêm, tên, tác giả, điểm, năm.
* Không có kết quả → nút "Search online" chuyển sang Discover (tìm trong API ngoài).

### 5.6 Error handling – chi tiết (Lab 7/8: "handle error situations in a meaningful way")
* **Cây exception** `AppError` → `ValidationError` (422), `NotFoundError` (404), `AuthError` (401), `MetadataProviderError` (502), `InvalidTransitionError`.
* Một **error handler trung tâm** trong `create_app`: web → flash message đỏ + quay lại trang trước; API → JSON `{"error": "..."}` với status code đúng.
* Validate đầu vào: tiêu đề bắt buộc, số trang/năm/rating phải là số trong khoảng, URL ảnh phải http(s) (chặn `javascript:`), trang hiện tại ≤ tổng số trang, email/SĐT đúng định dạng, mật khẩu ≥ 8 ký tự có chữ và số.
* Trang 404/500 riêng; lỗi 500 rollback transaction DB.
* API ngoài lỗi → website vẫn chạy, hiển thị bìa thay thế (gradient + tên sách) và thông báo "We couldn't reach the book APIs…".

### 5.7 Cơ sở dữ liệu

| Bảng | Cột chính | Ghi chú |
|---|---|---|
| users | id, full_name, email (unique), phone (unique), password_hash, yearly_goal | |
| books | id, user_id (FK), title, authors, category, subcategory, language, year, keywords, search_hint, search_text, isbn, publisher, description, page_count, cover_url, cover_local, external_source/id/link, metadata_status, status, current_page, rating (CHECK 1..5), review, is_favourite, started_at, finished_at | 1 user – n books |
| reading_sessions | id, book_id, day, pages, minutes, note | nguồn cho streak, heatmap, pace |
| lending_records | id, book_id, borrower_name, borrower_email, lent_on, returned_on | từ cột "Người mượn" |
| api_cache | cache_key (unique), payload JSON, fetched_at | cache API |
| password_reset_tokens | user_id, token, expires_at, used | quên mật khẩu |

Xoá sách → xoá luôn sessions và lending (cascade). Mọi truy vấn sách đều có điều kiện `user_id = current_user.id`.

### 5.8 Reuse & open source (Ch7 "Reuse", "Open source")
Flask, SQLAlchemy, Flask-Login, Werkzeug, Requests (giấy phép BSD/MIT/Apache) – dùng lại thay vì tự viết web server, ORM, hash mật khẩu. API dữ liệu mở Open Library. Quản lý cấu hình bằng `config.py` + biến môi trường; quản lý phiên bản bằng Git (Ch7 "Configuration management").

---

## 6. Thiết kế giao diện (UI/UX)

**Theme** lấy từ ảnh mẫu: nền teal đậm `#1c3436`, sidebar `#213d3f`, thẻ `#284646`, nhấn **vàng** `#fbd25e`, chữ sáng `#e8f1f0`, nền trang login xanh nhạt `#c9e9ec`.

| Thành phần ảnh mẫu | Giữ / bỏ / thay | Lý do |
|---|---|---|
| Sidebar icon bên trái + logo thư viện | Giữ: Home, Library, Discover, Stats, Lending, Add, Settings, Logout | Điều hướng nhanh |
| Tabs trên cùng + ô Search bo tròn + avatar | Giữ: Home / My Library / Discover / Insights | |
| "Previous Reading" | Thay bằng **Continue reading**: bìa + thanh tiến độ + ô nhập trang để log nhanh + ngày dự kiến đọc xong | Cá nhân hoá, hành động được ngay |
| "Subjects section" (ô vàng nổi bật) | Thay bằng **Your shelves** – số sách theo chủ đề *của chính người dùng*, ô lớn nhất tô vàng | Dữ liệu cá nhân |
| "New books" | Thay bằng **Recently added** và **Picked for you from your to-read shelf** (gợi ý theo chủ đề đọc nhiều + tác giả được chấm cao) | |
| "Popular books", "Writers and Authors", "Special books" | **Bỏ** (theo yêu cầu) → thay cột phải bằng: *Reading personality*, *2026 reading goal* (vòng tròn %), *This week* (streak 🔥), *Recently finished*, *Lent to friends* | Website cá nhân hoá, phân tích người đọc |

**Màn hình login** (trước homepage): khung 2 cột – trái giới thiệu + màu sắc thương hiệu, phải form *Email or phone number*, *Password* (nút Show), *Remember me*, **Forgot password?**, *Create an account*.

**Trang Insights** (sáng tạo thêm): 4 KPI (sách xong/mục tiêu, tổng trang + giờ, streak, tốc độ trang/ngày & trang/giờ), biểu đồ trang/tháng, **heatmap 26 tuần** kiểu GitHub, donut chủ đề & trạng thái, ngôn ngữ (Việt/Anh), phân bố sao, sách xong theo tháng, **đọc nhiều vào thứ mấy**, top sách & tác giả, **"Reading personality"** (VD *The Mind Explorer* vì đọc nhiều Psychology) và **Insights** bằng lời (đi trước/sau tiến độ mục tiêu, môn được chấm cao nhất, trung bình mấy ngày xong 1 cuốn, cần bao lâu để đọc hết tủ sách "want to read").

---

## 7. Testing (Ch8)

`python -m pytest -v` → **47 test, tất cả pass**.

| Mức test (Ch8) | File | Ví dụ |
|---|---|---|
| Unit testing | `tests/test_domain.py` | bỏ dấu, similarity, state machine hợp lệ/không hợp lệ |
| **Partition testing** (Ch8 "Equivalence partitioning") | `test_add_validation` (parametrize) | rating 7 (ngoài khoảng), page "abc" (sai kiểu), URL `javascript:` (không hợp lệ), tiêu đề rỗng |
| Component / interface testing | `tests/test_library.py`, `tests/test_metadata.py` | LibraryService CRUD, cô lập dữ liệu giữa 2 user, import CSV cp1258 có dòng trống; provider trả JSON hỏng; fallback sang Google; tất cả API sập → báo lỗi; cache tránh gọi API lần 2; circuit breaker |
| System testing qua HTTP | `tests/test_routes.py` | bắt buộc đăng nhập, login bằng SĐT, CRUD qua REST API (201/422/204/404), luồng web thêm → sửa → tìm → xoá |
| Test double | `FakeHttp` trong `conftest.py` | Thay API thật → test nhanh, không phụ thuộc mạng (Ch8 "Automated testing") |

Release/acceptance testing: chạy theo kịch bản demo ở mục 10 với account Minh Anh.

---

## 8. Bảo mật & đạo đức (Ch1 – Software engineering ethics)
Mật khẩu băm PBKDF2; CSRF token; thông báo login không tiết lộ email tồn tại; reset token ngẫu nhiên 32 byte, hết hạn 1 giờ, dùng 1 lần; mỗi user chỉ truy cập sách của mình. Dữ liệu người mượn (tên, email sinh viên) là dữ liệu cá nhân → chỉ hiển thị cho chủ tài khoản. Lịch sử đọc của tài khoản demo là **dữ liệu sinh tự động** và được ghi rõ trong README (trung thực khi demo).

---

## 9. Bảng đối chiếu yêu cầu → hiện thực (checklist chấm điểm)

| Yêu cầu | Đã làm | Xem ở |
|---|---|---|
| Book catalog | ✅ 116 sách của Minh Anh, chi tiết sách, bìa, metadata | `/library`, `/books/<id>` |
| Search | ✅ không dấu, nhiều từ, lọc, sắp xếp; tìm online | `/library?q=`, `/discover` |
| Reading status | ✅ 4 trạng thái + state machine + tự chuyển khi log trang | trang chi tiết, Home |
| Ratings | ✅ 1–5★ + review, thống kê phân bố sao | trang chi tiết, Insights |
| Reading statistics | ✅ goal, streak, pace, heatmap, biểu đồ, personality, insights | `/stats`, Home |
| REST API integration | ✅ Open Library + Google Books, timeout/retry/fallback/cache | `services/metadata/` |
| Data normalization | ✅ `BookMetadata`, `Normalizer`, CSV tiếng Việt | mục 5.4 |
| Error handling | ✅ exception hierarchy, handler trung tâm, validate, circuit breaker | mục 5.6 |
| Login (email/SĐT, password, quên mật khẩu) | ✅ | `/login`, `/forgot-password` |
| Mỗi account 1 homepage, dữ liệu riêng, có DB | ✅ SQLite + 2 account demo | `/home` |
| Add / Search / Delete / Update | ✅ web + REST API | `/books/*`, `/api/books` |
| Theme teal + vàng theo ảnh | ✅ | `static/css/style.css` |
| Dữ liệu account Minh Anh từ CSV + bìa từ Internet | ✅ `seed.py` (bìa tải khi chạy seed có Internet) | `data/minh_anh_books.csv` |
| Dùng kiến thức lecture & lab | ✅ | mục 1–8 |

---

## 10. Kịch bản demo (D2 – 30%)
1. Mở `http://127.0.0.1:5000` → màn hình login. Bấm **Forgot password?** để cho thấy luồng reset (link hiện trên màn hình).
2. Đăng nhập bằng **SĐT** `0901234567` / `MinhAnh2026` → Home của Minh Anh.
3. *Continue reading*: nhập trang mới cho "Thăm dò tiềm thức" → Log → % tăng, streak cập nhật.
4. *Search* "tu duy" (không dấu) → ra "Tư duy nhanh và chậm"; lọc *Psychology + Finished*.
5. *Add*: gõ "Atomic Habits" vào ô Quick fill → chọn kết quả → form tự điền + bìa → Save.
6. *Update*: đổi trạng thái → Finished, chấm 5★, viết review. Thử chuyển Finished → Paused để thấy thông báo lỗi state machine.
7. *Delete* cuốn vừa thêm (có hộp xác nhận).
8. *Insights*: giải thích biểu đồ, heatmap, personality.
9. *Discover*: gợi ý "Because you read Psychology…", thêm 1 sách.
10. *Lending*: thấy sách quá hạn 30 ngày, bấm Returned.
11. Đăng xuất → đăng nhập `guest@shelfwise.demo` → thư viện khác hẳn (chứng minh dữ liệu tách theo account).
12. Tắt Wi-Fi → mở Discover → thông báo lỗi thân thiện, các trang khác vẫn chạy (error handling).
13. Chạy `python -m pytest -v` cho thấy 47 test pass.

## 11. Hạn chế & hướng phát triển
* Chưa gửi email thật cho "quên mật khẩu" (cần SMTP).
* Bản dịch tiếng Việt ít có trên Open Library/Google Books → dùng bìa bản tiếng Anh; có thể thêm nguồn Việt Nam (Fahasa, Tiki – nếu có API).
* Có thể thêm: nhắc trả sách qua email, đọc mã vạch ISBN bằng camera, xuất báo cáo PDF, triển khai lên Render/Railway với PostgreSQL.
