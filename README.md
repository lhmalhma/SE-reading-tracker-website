# Garden of words – Digital Library & Reading Tracker

Mini-project **Problem 1.5 – Digital Library and Reading Tracker** (Software Engineering, HCMIU).
An English-language web application, written in **Python (OOP) + Flask + SQLite**, that lets each user:

* sign in (email **or** phone number + password, with "forgot password"),
* keep a **private book catalogue** (add / search / update / delete),
* track **reading status and page progress**, log reading sessions, **rate and review** books,
* see **personal reading statistics** (goal, streaks, pace, monthly pages, subjects, languages, ratings…),
* **discover** new books and auto-fill book details & covers from **Open Library** and **Google Books** REST APIs,
* manage books **lent to friends** (imported from the borrower columns of the CSV).

---

## 1. Requirements

* Python **3.10+** (tested on 3.13)
* Internet connection the first time you seed (to download covers/metadata). The site still works offline.

## 2. Install & run (Windows / macOS / Linux)

```bash
# 1) open a terminal in this folder (the one containing run.py)
cd reading_tracker

# 2) create and activate a virtual environment
python -m venv venv
#   Windows:      venv\Scripts\activate
#   macOS/Linux:  source venv/bin/activate

# 3) install the libraries
pip install -r requirements.txt

# 4) create the database + demo account "Minh Anh" (imports data/minh_anh_books.csv
#    and downloads covers/metadata from Open Library / Google Books; takes ~1-3 minutes)
python seed.py

# 5) start the website
python run.py
```

Open **http://127.0.0.1:5000** in your browser.

| Account | Sign-in | Password |
|---|---|---|
| Minh Anh (demo, 116 books) | `minhanh@shelfwise.demo` or phone `0941022706` | `MinhAnh2026` |
| Guest Reader (separate library) | `guest@shelfwise.demo` or phone `0912345678` | `Guest2026` |

You can also create new accounts on the **Create an account** page – each account gets its own empty library.

### Useful seed options

```bash
python seed.py --reset     # delete the database and rebuild everything
python seed.py --no-api    # build without internet (books show generated covers)
python seed.py --enrich    # later: fetch covers/metadata only for books that still miss them
```

Inside the website you can also press **"⟳ Fetch missing covers"** (My Library page) or
**"⟳ Refresh from book APIs"** (book detail page).

Optional: set `GOOGLE_BOOKS_API_KEY` (environment variable) for a higher Google Books quota.
Without a key the app uses Open Library first and Google Books' anonymous quota as fallback.

## 3. Run the automated tests

```bash
pip install pytest        # already in requirements.txt
python -m pytest -v       # 47 tests: unit, component (service), API-integration (mocked) and system (HTTP) tests
```

## 4. Project structure

```
reading_tracker/
├── run.py                     # entry point (python run.py)
├── seed.py                    # creates DB, demo accounts, imports CSV, fetches covers
├── config.py                  # Config / TestConfig classes
├── requirements.txt
├── data/minh_anh_books.csv    # Minh Anh's book list (cleaned, UTF-8)
├── instance/library.db        # SQLite database (created by seed.py)
├── app/
│   ├── __init__.py            # application factory, CSRF, error handlers
│   ├── models.py              # ORM classes: User, Book, ReadingSession, LendingRecord, ApiCache, PasswordResetToken
│   ├── errors.py              # exception hierarchy (AppError → ValidationError, NotFoundError, MetadataProviderError…)
│   ├── domain/
│   │   ├── reading_status.py  # ReadingStatus enum + ReadingStateMachine
│   │   └── text.py            # Vietnamese-aware normalisation, similarity
│   ├── services/
│   │   ├── library_service.py # CRUD, search, progress, rating, lending (business rules)
│   │   ├── statistics.py      # ReadingStatistics (personal analytics)
│   │   ├── auth_service.py    # register / login / reset password
│   │   ├── csv_importer.py    # CSV import with encoding detection
│   │   ├── vietnamese_repair.py
│   │   └── metadata/          # REST API integration
│   │       ├── base.py        # BookMetadata + Normalizer + abstract MetadataProvider
│   │       ├── open_library.py, google_books.py   # concrete providers (polymorphism)
│   │       ├── http.py        # HttpClient: timeout, retry, back-off
│   │       └── service.py     # MetadataService: fallback chain, cache, circuit breaker, cover cache
│   ├── routes/                # controllers: auth, main (home/stats/lending/settings), books, discover, api (REST JSON)
│   ├── templates/             # Jinja2 views (dark-teal + yellow theme)
│   └── static/                # css, js, covers/ (downloaded cover cache)
└── tests/                     # pytest test suite
```

## 5. REST API (JSON, requires sign-in)

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/books?q=&status=&category=&language=&sort=` | list / search my books |
| POST | `/api/books` | add a book (`{"title": "...", "authors": "..."}`) |
| GET / PUT / DELETE | `/api/books/<id>` | read / update / delete |
| POST | `/api/books/<id>/progress` | log progress (`{"current_page": 120, "minutes": 30}`) |
| GET | `/api/metadata/search?q=` | search Open Library / Google Books |
| GET | `/api/stats` | my reading statistics |

Write requests need the `X-CSRF-Token` header (value in the page's `<meta name="csrf-token">`).

## 6. Notes about the data

* The original spreadsheet was saved in a legacy Windows code page, so many Vietnamese letters had been
  replaced by `?` (e.g. `Ti?ng Vi?t`). `data/minh_anh_books.csv` is the repaired UTF-8 version; the importer
  also repairs the original file automatically (`app/services/vietnamese_repair.py`) and skips the 44 empty rows.
* A `Search hint` column gives the English title of Vietnamese translations (e.g. *Rừng Na-uy → Norwegian Wood*)
  so the APIs can find a cover. When only the English edition exists in the APIs, its cover is used.
* Book list and lending records are real (from the CSV). Minh Anh's reading history (status, page progress,
  dates, ratings) is **generated demo data** (fixed random seed) so the statistics pages have something to show.
* "Forgot password" has no mail server in this prototype: the reset link is shown on screen and printed in the console.

## Password reset e-mails

Reset links are e-mailed through any SMTP server. Set these environment variables before `python run.py`
(example for Gmail - use an App Password, not your normal password):

```
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USERNAME=you@gmail.com
MAIL_PASSWORD=<16-character app password>
MAIL_SENDER="Garden of Words <you@gmail.com>"
```

Without `MAIL_SERVER` the app runs in prototype mode: the link is shown on the page and printed in the console.
Typing a phone number on the "Reset password" page sends the link to that account's e-mail.

## Book covers

`python fetch_covers.py` looks for a cover for every book that has none (Open Library, Google Books, Tiki,
Goodreads, ISBN look-ups) and writes `data/covers.csv`. Paste an image URL into the `cover_url` column of any
row marked `missing` and run the script again to use it.
