"""Find a cover image for every book that still has none.

    python fetch_covers.py            # search all sources, then write data/covers.csv
    python fetch_covers.py --retry    # also retry books an earlier run marked "not found"

Order of attempts for each book (stops at the first image that downloads):
  1. data/covers.csv  - a cover_url you typed in by hand always wins
  2. ISBN             - Open Library covers by ISBN, then Amazon's ISBN-10 image
  3. Catalogue match  - Open Library -> Google Books -> Tiki (best title/author match)
  4. Plain search     - "title author" and "title" on all three sources

data/covers.csv lists every book with its cover source, so you can see what is missing,
paste an image URL into the cover_url column for any book, and run the script again.
"""
import csv
import os
import sys

from app import create_app
from app.extensions import db
from app.models import Book

CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "covers.csv")
COLUMNS = ["book_id", "title", "authors", "isbn", "cover_url", "source", "status"]


def read_overrides():
    """Manual cover URLs from a previous covers.csv (only rows whose book still lacks a cover matter)."""
    if not os.path.exists(CSV_PATH):
        return {}
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as fh:
        return {int(r["book_id"]): r["cover_url"].strip() for r in csv.DictReader(fh)
                if r.get("book_id", "").isdigit() and r.get("cover_url", "").strip() and r.get("status") != "ok"}


def source_of(book):
    url = book.cover_url or ""
    for key, label in (("openlibrary", "Open Library"), ("googleapis", "Google Books"), ("books.google", "Google Books"),
                       ("tikicdn", "Tiki"), ("amazon", "Amazon")):
        if key in url:
            return label
    return "manual" if url else ""


def main(retry=False):
    app = create_app()
    with app.app_context():
        svc = app.metadata_service()
        overrides = read_overrides()
        books = Book.query.order_by(Book.id).all()
        todo = [b for b in books if not b.cover_local]
        print(f"{len(books)} books, {len(todo)} without a cover.")
        for i, book in enumerate(todo, 1):
            found = False
            if book.id in overrides:
                name = svc.cache_cover(overrides[book.id], f"book_{book.id}")
                if name:
                    book.cover_local, book.cover_url, found = name, overrides[book.id], True
            if not found:
                found = svc.cover_from_isbn(book)
            if not found and (retry or book.metadata_status != "not_found"):
                svc.enrich(book)
                found = bool(book.cover_local)
            if not found:
                found = svc.cover_from_free_text(book)
            if found and book.metadata_status != "ok":
                book.metadata_status = "ok"
            db.session.commit()
            print(f"[{i}/{len(todo)}] {'OK  ' if found else 'MISS'} {book.title[:70]}")

        os.makedirs(os.path.dirname(CSV_PATH), exist_ok=True)
        with open(CSV_PATH, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(COLUMNS)
            for b in books:
                ok = bool(b.cover_local)
                writer.writerow([b.id, b.title, b.authors or "", b.isbn or "",
                                 b.cover_url if ok else overrides.get(b.id, ""), source_of(b) if ok else "",
                                 "ok" if ok else "missing"])
        missing = sum(1 for b in books if not b.cover_local)
        print(f"\nDone. {len(books) - missing} with cover, {missing} missing. Report: {CSV_PATH}")
        if missing:
            print("Tip: paste an image URL into the cover_url column of the missing rows and run again.")


if __name__ == "__main__":
    main(retry="--retry" in sys.argv)
