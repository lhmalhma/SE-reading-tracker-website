"""LibraryService - business logic for one user's collection.

Directly inspired by the Course class of Lab 7 (add / display / search / delete / update),
but backed by a database and with validation + meaningful errors."""
from datetime import date

from sqlalchemy import or_

from app.errors import NotFoundError, ValidationError
from app.extensions import db
from app.models import Book, ReadingSession, LendingRecord
from app.domain.reading_status import ReadingStatus, ReadingStateMachine
from app.domain.text import normalize_for_search


class BookValidator:
    REQUIRED = ("title",)

    @staticmethod
    def _int(value, field, lo=None, hi=None):
        if value in (None, ""):
            return None
        try:
            v = int(value)
        except (TypeError, ValueError):
            raise ValidationError(f"{field} must be a whole number.")
        if lo is not None and v < lo or hi is not None and v > hi:
            raise ValidationError(f"{field} must be between {lo} and {hi}.")
        return v

    @classmethod
    def clean(cls, data, partial=False):
        out = {}
        for key in ("title", "authors", "category", "subcategory", "language", "keywords",
                    "isbn", "publisher", "description", "cover_url", "review", "search_hint"):
            if key in data:
                out[key] = " ".join(str(data[key] or "").split()) if key not in ("description", "review") \
                    else str(data[key] or "").strip()
        if not partial and not out.get("title"):
            raise ValidationError("Title is required.")
        if "title" in out and len(out["title"]) > 300:
            raise ValidationError("Title is too long (max 300 characters).")
        if "year" in data:
            out["year"] = cls._int(data["year"], "Year", 0, date.today().year + 1)
        if "page_count" in data:
            out["page_count"] = cls._int(data["page_count"], "Page count", 1, 20000)
        if "current_page" in data:
            out["current_page"] = cls._int(data["current_page"], "Current page", 0, 20000)
        if "rating" in data:
            out["rating"] = cls._int(data["rating"], "Rating", 1, 5)
        if "status" in data and data["status"]:
            out["status"] = ReadingStatus.parse(data["status"]).value
        if out.get("cover_url") and not out["cover_url"].startswith(("http://", "https://")):
            raise ValidationError("Cover URL must start with http:// or https://")
        return out


class LibraryService:
    SORTS = {
        "recent": Book.created_at.desc(),
        "title": Book.title.asc(),
        "author": Book.authors.asc(),
        "rating": Book.rating.desc(),
        "progress": Book.current_page.desc(),
        "year": Book.year.desc(),
    }

    def __init__(self, user):
        self.user = user

    # ---------------- READ ----------------
    def get(self, book_id):
        book = Book.query.filter_by(id=book_id, user_id=self.user.id).first()
        if not book:
            raise NotFoundError("Book not found in your library.")
        return book

    def all(self):
        return self.user.books.order_by(Book.created_at.desc()).all()

    def by_status(self, status, limit=None):
        q = self.user.books.filter_by(status=ReadingStatus(status).value).order_by(Book.updated_at.desc())
        return q.limit(limit).all() if limit else q.all()

    def search(self, query="", status=None, category=None, language=None, sort="recent", favourites=False):
        """Accent-insensitive multi-word search (every word must match somewhere)."""
        q = self.user.books
        for word in normalize_for_search(query).split():
            q = q.filter(Book.search_text.like(f"%{word}%"))
        if status:
            q = q.filter(Book.status == ReadingStatus.parse(status).value)
        if category:
            q = q.filter(or_(Book.category == category, Book.subcategory == category))
        if language:
            q = q.filter(Book.language == language)
        if favourites:
            q = q.filter(Book.is_favourite.is_(True))
        order = self.SORTS.get(sort, self.SORTS["recent"])
        return q.order_by(order, Book.id.desc()).all()

    def categories(self):
        rows = db.session.query(Book.category, db.func.count(Book.id)) \
            .filter(Book.user_id == self.user.id).group_by(Book.category) \
            .order_by(db.func.count(Book.id).desc()).all()
        return [(c or "General", n) for c, n in rows]

    def languages(self):
        rows = db.session.query(Book.language).filter(Book.user_id == self.user.id).distinct().all()
        return sorted(r[0] for r in rows if r[0])

    def find_duplicate(self, title, authors=""):
        key = normalize_for_search(title)
        for b in self.user.books.all():
            if normalize_for_search(b.title) == key and \
                    (not authors or normalize_for_search(b.authors) == normalize_for_search(authors)):
                return b
        return None

    # ---------------- CREATE ----------------
    def add(self, data, allow_duplicate=False):
        clean = BookValidator.clean(data)
        if not allow_duplicate and self.find_duplicate(clean["title"], clean.get("authors", "")):
            raise ValidationError(f"'{clean['title']}' is already in your library.")
        book = Book(user_id=self.user.id, **clean)
        book.category = book.category or "General"
        self._sync_dates(book, None)
        book.rebuild_search_text()
        db.session.add(book)
        db.session.commit()
        return book

    # ---------------- UPDATE ----------------
    def update(self, book_id, data):
        book = self.get(book_id)
        clean = BookValidator.clean(data, partial=True)
        old_status = book.status
        if "status" in clean:
            ReadingStateMachine.change(old_status, clean["status"])
        for k, v in clean.items():
            setattr(book, k, v)
        if book.page_count and book.current_page and book.current_page > book.page_count:
            raise ValidationError("Current page cannot be greater than the page count.")
        self._sync_dates(book, old_status)
        book.rebuild_search_text()
        db.session.commit()
        return book

    def change_status(self, book_id, new_status):
        return self.update(book_id, {"status": new_status})

    def rate(self, book_id, rating, review=None):
        data = {"rating": rating}
        if review is not None:
            data["review"] = review
        return self.update(book_id, data)

    def toggle_favourite(self, book_id):
        book = self.get(book_id)
        book.is_favourite = not book.is_favourite
        db.session.commit()
        return book

    def log_progress(self, book_id, current_page, minutes=0, note=None, day=None):
        """Record today's reading: updates current page, creates a ReadingSession,
        and moves the status automatically (want->reading, reading->finished)."""
        book = self.get(book_id)
        page = BookValidator._int(current_page, "Current page", 0, 20000) or 0
        if book.page_count and page > book.page_count:
            raise ValidationError(f"This book only has {book.page_count} pages.")
        pages_read = max(0, page - (book.current_page or 0))
        old_status = book.status
        book.current_page = page
        if book.status in (ReadingStatus.WANT_TO_READ.value, ReadingStatus.ABANDONED.value) and page > 0:
            book.status = ReadingStatus.READING.value
        if book.page_count and page >= book.page_count:
            book.status = ReadingStatus.FINISHED.value
        self._sync_dates(book, old_status)
        if pages_read or minutes:
            db.session.add(ReadingSession(book_id=book.id, day=day or date.today(), pages=pages_read,
                                          minutes=BookValidator._int(minutes, "Minutes", 0, 1440) or 0, note=note))
        db.session.commit()
        return book, pages_read

    @staticmethod
    def _sync_dates(book, old_status):
        today = date.today()
        if book.status == ReadingStatus.READING.value and not book.started_at:
            book.started_at = today
        if book.status == ReadingStatus.FINISHED.value:
            book.finished_at = book.finished_at if old_status == ReadingStatus.FINISHED.value and book.finished_at else today
            book.started_at = book.started_at or today
            if book.page_count:
                book.current_page = book.page_count
        elif old_status == ReadingStatus.FINISHED.value:
            book.finished_at = None
        if book.status == ReadingStatus.WANT_TO_READ.value:
            book.current_page = 0 if old_status != ReadingStatus.WANT_TO_READ.value else book.current_page

    # ---------------- DELETE ----------------
    def delete(self, book_id):
        book = self.get(book_id)
        title = book.title
        db.session.delete(book)
        db.session.commit()
        return title

    # ---------------- LENDING ----------------
    def lend(self, book_id, borrower_name, borrower_email=None, lent_on=None):
        book = self.get(book_id)
        if not (borrower_name or "").strip():
            raise ValidationError("Borrower name is required.")
        if book.active_loan:
            raise ValidationError(f"'{book.title}' is already lent to {book.active_loan.borrower_name}.")
        rec = LendingRecord(book_id=book.id, borrower_name=borrower_name.strip(),
                            borrower_email=(borrower_email or "").strip() or None, lent_on=lent_on or date.today())
        db.session.add(rec)
        db.session.commit()
        return rec

    def return_book(self, book_id):
        book = self.get(book_id)
        loan = book.active_loan
        if not loan:
            raise ValidationError("This book is not lent out.")
        loan.returned_on = date.today()
        db.session.commit()
        return loan

    def active_loans(self):
        return LendingRecord.query.join(Book).filter(Book.user_id == self.user.id,
                                                     LendingRecord.returned_on.is_(None)) \
            .order_by(LendingRecord.lent_on.asc()).all()
