"""Create the database and the demo account "Minh Anh".

    python seed.py              # create DB, import data/minh_anh_books.csv, fetch covers from the APIs
    python seed.py --no-api     # same, but skip the external API (offline)
    python seed.py --reset      # delete the existing database first
    python seed.py --enrich     # only (re)fetch covers/metadata for books that don't have them yet

The reading history (status, pages, dates, ratings) of the demo account is generated
deterministically (fixed random seed) so the statistics pages have realistic data to show.
The book list and the lending records come from the real CSV file.
"""
import argparse
import os
import random
import sys
from datetime import date, timedelta

from app import create_app
from app.extensions import db
from app.models import User, Book, ReadingSession
from app.domain.reading_status import ReadingStatus
from app.services.auth_service import AuthService
from app.services.csv_importer import CsvBookImporter

BASE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(BASE, "data", "minh_anh_books.csv")
DEMO = {"full_name": "Minh Anh", "email": "minhanh@shelfwise.demo", "phone": "0901234567", "password": "MinhAnh2026"}
GUEST = {"full_name": "Guest Reader", "email": "guest@shelfwise.demo", "phone": "0912345678", "password": "Guest2026"}

# Books the demo reader has finished / is reading (titles must exist in the CSV)
FINISHED = [
    "Tư duy nhanh và chậm (Thinking Fast and Slow)", "Rừng Na-uy", "Phía nam biên giới, Phía tây mặt trời",
    "Tôi nói gì về chạy bộ", "Vụ án", "Số đỏ", "Câu chuyện dòng sông", "Nghệ thuật yêu: truy vấn về bản chất tình yêu",
    "Thế hệ lo âu", "Trò chơi tâm lý", "7 Bài học rưỡi về não bộ", "Cái tôi và cái nó", "Phải trái đúng sai",
    "Những nhà tư tưởng lớn: Nietzsche trong 60 phút", "Khủng hoảng hiện sinh", "Hiểu về trái tim",
    "Trong Mỗi Chúng Ta Đều Có Một Đứa Trẻ Cần Vỗ Về", "Hai Mặt Của Gia Đình", "Tôi tự học",
    "Nghệ thuật tư duy phản biện", "Rèn Luyện Tư Duy Phản Biện", "Debt - Nợ - Sợi Xích Vô Hình 5000 Năm",
    "23 Things They Don't Tell You About Capitalism", "Economics: The User's Guide",
    "Poor Economics: A Radical Rethinking of the Way to Fight Global Poverty", "Animal Spirits",
    "The Body Keeps The Score - Brain, Mind, and Body in the Healing of Trauma",
    "When The Body Says No: Exploring The Stress-disease Connection", "The Power of Now: A Guide to Spiritual Enlightenment",
    "Mistakes Were Made (But Not By Me)", "Consciousness - A Very Short Introduction",
    "Philosophy - A Very Short Introduction", "The Social Animal", "Games People Play: The Basic Handbook of Transactional Analysis",
    "Cuộc Đời Của Nấm - Entangled Life", "Cuộc cách mạng một-cọng-rơm", "Việt Nam sử lược",
    "The Penguin History of Modern Vietnam", "Trung Quốc thoát khỏi bẫy nghèo như thế nào?",
]
READING = [
    "Debt: The First 5,000 Years, Updated and Expanded", "The Age of Revolution: 1789 - 1848",
    "Freud & Jung: A Dual Introduction", "Thăm dò tiềm thức",
    "Mười ba học thuyết về bản tính con người",
]
ABANDONED = ["Introductory Econometrics", "Biological Psychology", "The Penguin Dictionary of Critical Theory"]
FAVOURITES = ["Rừng Na-uy", "Tư duy nhanh và chậm (Thinking Fast and Slow)", "The Body Keeps The Score - Brain, Mind, and Body in the Healing of Trauma",
              "Câu chuyện dòng sông", "Poor Economics: A Radical Rethinking of the Way to Fight Global Poverty"]


def estimate_pages(book, rng):
    t = (book.title + " " + (book.keywords or "")).lower()
    if "very short introduction" in t or "60 phút" in t or "dẫn luận" in t:
        return rng.randint(130, 190)
    if "textbook" in t or "econometrics" in t or "dictionary" in t:
        return rng.randint(520, 820)
    return rng.randint(200, 430)


def build_sessions(book, start, end, rng, total_pages):
    """Spread total_pages over reading days between start and end (skipping some days)."""
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    active = [d for d in days if rng.random() < 0.6] or [end]
    if end not in active:
        active.append(end)
    weights = [rng.uniform(0.5, 1.6) * (1.35 if d.weekday() >= 5 else 1) for d in active]
    s = sum(weights)
    remaining = total_pages
    for i, (d, w) in enumerate(zip(active, weights)):
        pages = remaining if i == len(active) - 1 else min(remaining, max(1, round(total_pages * w / s)))
        remaining -= pages
        if pages > 0:
            db.session.add(ReadingSession(book_id=book.id, day=d, pages=pages, minutes=round(pages * rng.uniform(1.4, 2.4))))


def generate_history(user, today=None):
    rng = random.Random(24003)
    today = today or date.today()
    books = {b.title: b for b in user.books.all()}
    for b in books.values():
        if not b.page_count:
            b.page_count = estimate_pages(b, rng)

    # finished books: ~70% this year, the rest last year; most recent first
    n = len(FINISHED)
    for i, title in enumerate(FINISHED):
        b = books.get(title)
        if not b:
            print("  ! not in CSV:", title)
            continue
        days_ago = int(4 + (i / n) ** 1.15 * 520) + rng.randint(0, 6)
        finished = today - timedelta(days=days_ago)
        started = finished - timedelta(days=max(3, round(b.page_count / rng.uniform(18, 40))))
        b.status, b.started_at, b.finished_at, b.current_page = "finished", started, finished, b.page_count
        b.rating = rng.choices([5, 4, 3, 2], weights=[45, 38, 14, 3])[0]
        if title in FAVOURITES:
            b.rating, b.is_favourite = 5, True
        build_sessions(b, started, finished, rng, b.page_count)

    for i, title in enumerate(READING):
        b = books.get(title)
        if not b:
            continue
        started = today - timedelta(days=rng.randint(8, 24))
        b.status, b.started_at = "reading", started
        b.current_page = round(b.page_count * rng.uniform(0.18, 0.78))
        # reading every day for the last 9 days -> visible streak
        build_sessions(b, started, today - timedelta(days=i % 2), rng, b.current_page)
        for k in range(9):
            db.session.add(ReadingSession(book_id=b.id, day=today - timedelta(days=k), pages=0, minutes=0))

    for title in ABANDONED:
        b = books.get(title)
        if b:
            started = today - timedelta(days=rng.randint(60, 200))
            b.status, b.started_at = "abandoned", started
            b.current_page = round(b.page_count * rng.uniform(0.08, 0.3))
            build_sessions(b, started, started + timedelta(days=rng.randint(4, 12)), rng, b.current_page)

    # guarantee the streak: at least a few pages on each of the last 9 days
    db.session.flush()
    reading_ids = [books[t].id for t in READING if t in books]
    for k in range(9):
        d = today - timedelta(days=k)
        s = ReadingSession.query.filter(ReadingSession.book_id.in_(reading_ids), ReadingSession.day == d,
                                        ReadingSession.pages > 0).first()
        if not s:
            empty = ReadingSession.query.filter(ReadingSession.book_id.in_(reading_ids), ReadingSession.day == d).first()
            empty.pages, empty.minutes = rng.randint(8, 30), rng.randint(15, 50)
    ReadingSession.query.filter(ReadingSession.pages == 0, ReadingSession.minutes == 0).delete()
    for b in books.values():
        b.rebuild_search_text()
    db.session.commit()


def ensure_user(data, goal=30):
    user = AuthService.find_by_identifier(data["email"])
    if user:
        return user, False
    user = AuthService.register(data["full_name"], data["email"], data["password"], data["phone"])
    user.yearly_goal = goal
    user.favourite_quote = "A reader lives a thousand lives before he dies."
    db.session.commit()
    return user, True


def enrich_all(app, user, only_missing=True):
    svc = app.metadata_service()
    books = user.books.order_by(Book.id).all()
    todo = [b for b in books if not only_missing or b.metadata_status != "ok" or not b.cover_src]
    print(f"Fetching metadata/covers for {len(todo)} books from Open Library / Google Books (cached after first run)...")
    stats = {"ok": 0, "not_found": 0, "error": 0}
    for i, b in enumerate(todo, 1):
        status = svc.enrich(b)
        stats[status] += 1
        db.session.commit()
        print(f"  [{i:3}/{len(todo)}] {status:9} {b.title[:70]}")
        if status == "error" and stats["error"] >= 5 and stats["ok"] == 0:
            print("  ! The book APIs look unreachable - stopping. Run `python seed.py --enrich` later.")
            break
    print("Metadata summary:", stats)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--no-api", action="store_true")
    p.add_argument("--reset", action="store_true")
    p.add_argument("--enrich", action="store_true")
    args = p.parse_args()

    app = create_app()
    with app.app_context():
        if args.reset:
            db.drop_all()
            db.create_all()
        if args.enrich:
            user = AuthService.find_by_identifier(DEMO["email"])
            if not user:
                sys.exit("Demo user not found - run `python seed.py` first.")
            enrich_all(app, user)
            return

        user, created = ensure_user(DEMO)
        if not created:
            print("Demo account already exists (use --reset to rebuild).")
            return
        with open(CSV_PATH, "rb") as fh:
            result = CsvBookImporter(user).import_bytes(fh.read())
        print(result.summary())

        if not args.no_api and app.config["ENABLE_EXTERNAL_API"]:
            enrich_all(app, user, only_missing=False)
        generate_history(user)

        guest, _ = ensure_user(GUEST, goal=12)
        lib_titles = [("Sapiens: A Brief History of Humankind", "Yuval Noah Harari", "History"),
                      ("Atomic Habits", "James Clear", "Psychology"),
                      ("The Little Prince", "Antoine de Saint-Exupéry", "Literature")]
        from app.services.library_service import LibraryService
        for t, a, c in lib_titles:
            book = LibraryService(guest).add({"title": t, "authors": a, "category": c})
            if not args.no_api and app.config["ENABLE_EXTERNAL_API"]:
                app.metadata_service().enrich(book)
        db.session.commit()

        print("\nDone! Start the site with:  python run.py   ->  http://127.0.0.1:5000")
        print(f"Demo login: {DEMO['email']}  (or phone {DEMO['phone']})  /  password: {DEMO['password']}")
        print(f"Second account (separate library): {GUEST['email']} / {GUEST['password']}")


if __name__ == "__main__":
    main()
