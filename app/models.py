"""Persistence model (SQLAlchemy ORM). One User owns many Books; each Book has
ReadingSessions and LendingRecords. ApiCache stores raw normalised API answers.

UML (class diagram, Ch5):
    User 1 --- * Book 1 --- * ReadingSession
                     1 --- * LendingRecord
    ApiCache (independent)
"""
from app.clock import utcnow
from datetime import datetime, date

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from app.extensions import db
from app.domain.reading_status import ReadingStatus
from app.domain.text import normalize_for_search


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(20), unique=True, nullable=True, index=True)
    _password_hash = db.Column("password_hash", db.String(255), nullable=False)
    yearly_goal = db.Column(db.Integer, default=24)
    favourite_quote = db.Column(db.String(255))

    books = db.relationship("Book", back_populates="owner", cascade="all, delete-orphan", lazy="dynamic")

    # Encapsulation (Lab 6): the hash is "private"; only methods touch it.
    def set_password(self, raw):
        self._password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self._password_hash, raw)

    @property
    def first_name(self):
        return self.full_name.split()[-1] if self.full_name else ""

    @property
    def initials(self):
        parts = self.full_name.split()
        return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper() if parts else "?"


class Book(TimestampMixin, db.Model):
    __tablename__ = "books"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)

    # Catalogue data (from user / CSV)
    title = db.Column(db.String(300), nullable=False)
    authors = db.Column(db.String(300), default="")
    category = db.Column(db.String(80), default="General")
    subcategory = db.Column(db.String(80), default="")
    language = db.Column(db.String(40), default="English")
    year = db.Column(db.Integer)
    keywords = db.Column(db.String(300), default="")
    search_hint = db.Column(db.String(300), default="")   # English title|author for API lookup
    search_text = db.Column(db.Text, default="")           # normalised, accent-free text index

    # Metadata from external API
    isbn = db.Column(db.String(20))
    publisher = db.Column(db.String(200))
    description = db.Column(db.Text)
    page_count = db.Column(db.Integer)
    cover_url = db.Column(db.String(500))        # remote URL
    cover_local = db.Column(db.String(200))      # cached file name under static/covers
    external_source = db.Column(db.String(30))   # "openlibrary" | "googlebooks" | None
    external_id = db.Column(db.String(80))
    external_link = db.Column(db.String(500))
    metadata_status = db.Column(db.String(20), default="pending")  # pending|ok|not_found|error

    # Reading tracker
    status = db.Column(db.String(20), default=ReadingStatus.WANT_TO_READ.value, nullable=False)
    current_page = db.Column(db.Integer, default=0)
    rating = db.Column(db.Integer)               # 1..5
    review = db.Column(db.Text)
    is_favourite = db.Column(db.Boolean, default=False)
    started_at = db.Column(db.Date)
    finished_at = db.Column(db.Date)

    owner = db.relationship("User", back_populates="books")
    sessions = db.relationship("ReadingSession", back_populates="book", cascade="all, delete-orphan",
                               order_by="ReadingSession.day")
    loans = db.relationship("LendingRecord", back_populates="book", cascade="all, delete-orphan",
                            order_by="LendingRecord.lent_on.desc()")

    __table_args__ = (db.CheckConstraint("rating IS NULL OR (rating BETWEEN 1 AND 5)", name="ck_rating"),)

    def rebuild_search_text(self):
        self.search_text = normalize_for_search(
            " ".join(filter(None, [self.title, self.authors, self.category, self.subcategory,
                                   self.keywords, self.search_hint, self.publisher, self.isbn]))
        )

    @property
    def status_enum(self):
        return ReadingStatus(self.status)

    @property
    def progress_percent(self):
        if self.status == ReadingStatus.FINISHED.value:
            return 100
        if not self.page_count:
            return 0
        return max(0, min(100, round(100 * (self.current_page or 0) / self.page_count)))

    @property
    def cover_src(self):
        if self.cover_local:
            return f"/static/covers/{self.cover_local}"
        if self.cover_url:
            return self.cover_url
        # No cover yet but we know the ISBN: Open Library serves covers by ISBN directly
        # (default=false -> 404 instead of a blank image, so the template falls back nicely).
        isbn = "".join(ch for ch in (self.isbn or "") if ch.isdigit() or ch in "Xx")
        if len(isbn) in (10, 13):
            return f"https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"
        return None

    @property
    def active_loan(self):
        return next((l for l in self.loans if l.returned_on is None), None)

    @property
    def author_list(self):
        from app.domain.text import split_authors
        return split_authors(self.authors)

    def to_dict(self):
        return {
            "id": self.id, "title": self.title, "authors": self.authors, "category": self.category,
            "subcategory": self.subcategory, "language": self.language, "year": self.year,
            "keywords": self.keywords, "isbn": self.isbn, "publisher": self.publisher,
            "page_count": self.page_count, "cover": self.cover_src, "status": self.status,
            "current_page": self.current_page, "progress_percent": self.progress_percent,
            "rating": self.rating, "is_favourite": self.is_favourite,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "external_source": self.external_source,
        }


class ReadingSession(db.Model):
    """One row per day a user read a book: powers streaks, heat-map and pace statistics."""
    __tablename__ = "reading_sessions"
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey("books.id"), nullable=False, index=True)
    day = db.Column(db.Date, default=date.today, nullable=False)
    pages = db.Column(db.Integer, default=0, nullable=False)
    minutes = db.Column(db.Integer, default=0)
    note = db.Column(db.String(300))
    book = db.relationship("Book", back_populates="sessions")


class LendingRecord(db.Model):
    """Imported from the CSV 'borrower' columns: who borrowed which book and when."""
    __tablename__ = "lending_records"
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey("books.id"), nullable=False, index=True)
    borrower_name = db.Column(db.String(120), nullable=False)
    borrower_email = db.Column(db.String(160))
    lent_on = db.Column(db.Date)
    returned_on = db.Column(db.Date)
    book = db.relationship("Book", back_populates="loans")

    def days_out(self, today=None):
        if not self.lent_on:
            return None
        end = self.returned_on or (today or date.today())
        return (end - self.lent_on).days


class ApiCache(db.Model):
    """Cache of external API answers - avoids hitting rate limits and works offline."""
    __tablename__ = "api_cache"
    id = db.Column(db.Integer, primary_key=True)
    cache_key = db.Column(db.String(400), unique=True, nullable=False, index=True)
    payload = db.Column(db.Text, nullable=False)   # JSON (normalised BookMetadata list)
    fetched_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class PasswordResetToken(db.Model):
    __tablename__ = "password_reset_tokens"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    token = db.Column(db.String(80), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used = db.Column(db.Boolean, default=False)
