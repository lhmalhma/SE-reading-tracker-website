"""Import a book list from CSV (data normalisation).

Handles the real-world problems found in the library spreadsheet:
  * unknown encoding (UTF-8, UTF-8 with BOM, Windows-1258 Vietnamese, Latin-1)
  * Vietnamese or English headers (falls back to column position)
  * empty rows, extra spaces, missing years, several authors in one cell
  * borrower columns -> LendingRecord rows
"""
import csv
import io
from datetime import datetime

from app.extensions import db
from app.models import Book, LendingRecord
from app.domain.text import normalize_for_search
from app.services.vietnamese_repair import repair

ENCODINGS = ("utf-8-sig", "cp1258", "latin-1")

# canonical field -> accepted header spellings (normalised, accent-free)
HEADER_ALIASES = {
    "category": ["category 1", "linh vuc 1", "l nh v c 1", "l nh vuc 1"],
    "subcategory": ["category 2", "linh vuc 2", "l nh v c 2", "l nh vuc 2"],
    "title": ["title", "ten sach"],
    "authors": ["author", "authors", "ten tac gia ten tap chi", "ten tac gi ten t p chi", "ten tac gi ten tap chi"],
    "year": ["year", "nam xb", "n m xb"],
    "language": ["language", "ngon ngu", "ngon ng"],
    "keywords": ["keywords", "tu khoa lien quan", "t khoa lien quan", "t  khoa lien quan"],
    "borrower_name": ["borrower", "nguoi muon", "ng i m n", "ngu i mu n"],
    "borrow_date": ["borrow date", "ngay muon", "ngay m n", "ngay mu n"],
    "borrower_email": ["borrower email", "email nguoi muon", "email ng i m n", "email ngu i mu n"],
    "search_hint": ["search hint"],
}
POSITIONAL = ["category", "subcategory", "title", "authors", "year", "language", "keywords",
              "borrower_name", "borrow_date", "borrower_email", "search_hint"]
LANG_MAP = {"tieng viet": "Vietnamese", "vietnamese": "Vietnamese", "english": "English", "tieng anh": "English", "ti ng vi t": "Vietnamese"}


class CsvImportResult:
    def __init__(self):
        self.created, self.skipped_empty, self.duplicates, self.loans, self.errors = 0, 0, 0, 0, []
        self.encoding = None
        self.books = []

    def summary(self):
        return (f"Imported {self.created} books ({self.loans} lending records); "
                f"skipped {self.skipped_empty} empty rows and {self.duplicates} duplicates. Encoding: {self.encoding}.")


class CsvBookImporter:
    def __init__(self, user):
        self.user = user

    @staticmethod
    def decode(raw: bytes):
        for enc in ENCODINGS:
            try:
                return raw.decode(enc), enc
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace"), "utf-8 (lossy)"

    @staticmethod
    def map_headers(header):
        mapping = {}
        for idx, h in enumerate(header):
            key = normalize_for_search(h)
            for field, aliases in HEADER_ALIASES.items():
                if key in aliases:
                    mapping[idx] = field
        if "title" not in mapping.values():          # unknown headers -> use column order
            mapping = {i: f for i, f in enumerate(POSITIONAL[:len(header)])}
        return mapping

    @staticmethod
    def parse_year(value):
        value = (value or "").strip()
        return int(value) if value.isdigit() and 1000 <= int(value) <= 2100 else None

    @staticmethod
    def parse_date(value):
        value = (value or "").strip()
        for fmt in ("%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                continue
        return None

    @staticmethod
    def normalize_language(value):
        return LANG_MAP.get(normalize_for_search(value), (value or "").strip() or "English")

    def import_bytes(self, raw: bytes, skip_duplicates=True):
        text, enc = self.decode(raw)
        result = CsvImportResult()
        result.encoding = enc
        reader = csv.reader(io.StringIO(text))
        rows = list(reader)
        if not rows:
            return result
        mapping = self.map_headers(rows[0])
        existing = {normalize_for_search(b.title) for b in self.user.books.all()}
        for line_no, row in enumerate(rows[1:], start=2):
            if not any(c.strip() for c in row):
                result.skipped_empty += 1
                continue
            rec = {f: repair(" ".join((row[i] if i < len(row) else "").split())) for i, f in mapping.items()}
            if not rec.get("title"):
                result.errors.append(f"Line {line_no}: missing title")
                continue
            key = normalize_for_search(rec["title"])
            if skip_duplicates and key in existing:
                result.duplicates += 1
                continue
            existing.add(key)
            book = Book(
                user_id=self.user.id, title=rec["title"], authors=rec.get("authors", ""),
                category=rec.get("category") or "General", subcategory=rec.get("subcategory", ""),
                language=self.normalize_language(rec.get("language")), year=self.parse_year(rec.get("year")),
                keywords=rec.get("keywords", ""), search_hint=rec.get("search_hint", ""),
            )
            book.rebuild_search_text()
            db.session.add(book)
            if rec.get("borrower_name"):
                book.loans.append(LendingRecord(borrower_name=rec["borrower_name"],
                                                borrower_email=rec.get("borrower_email") or None,
                                                lent_on=self.parse_date(rec.get("borrow_date"))))
                result.loans += 1
            result.books.append(book)
            result.created += 1
        db.session.commit()
        return result
