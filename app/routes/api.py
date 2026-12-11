"""JSON REST API - the same business logic exposed as resources.

    GET    /api/books?q=&status=      list / search
    POST   /api/books                 create
    GET    /api/books/<id>            read
    PUT    /api/books/<id>            update
    DELETE /api/books/<id>            delete
    POST   /api/books/<id>/progress   log reading progress (current page)
    POST   /api/books/<id>/cover      find a missing cover image
    GET    /api/metadata/search?q=    external lookup (used by the Add-book form autofill)
    GET    /api/stats                 personal statistics
"""
from flask import Blueprint, jsonify, request, current_app
from flask_login import login_required, current_user

from app.errors import ValidationError, MetadataProviderError
from app.services.library_service import LibraryService
from app.services.statistics import ReadingStatistics

bp = Blueprint("api", __name__, url_prefix="/api")


def _json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return data


@bp.get("/books")
@login_required
def list_books():
    a = request.args
    books = LibraryService(current_user).search(a.get("q", ""), a.get("status") or None, a.get("category") or None,
                                                a.get("language") or None, a.get("sort", "recent"))
    return jsonify(count=len(books), books=[b.to_dict() for b in books])


@bp.post("/books")
@login_required
def create_book():
    book = LibraryService(current_user).add(_json())
    return jsonify(book.to_dict()), 201


@bp.get("/books/<int:book_id>")
@login_required
def get_book(book_id):
    return jsonify(LibraryService(current_user).get(book_id).to_dict())


@bp.put("/books/<int:book_id>")
@login_required
def update_book(book_id):
    return jsonify(LibraryService(current_user).update(book_id, _json()).to_dict())


@bp.delete("/books/<int:book_id>")
@login_required
def delete_book(book_id):
    LibraryService(current_user).delete(book_id)
    return "", 204


@bp.post("/books/<int:book_id>/progress")
@login_required
def book_progress(book_id):
    data = _json()
    book, pages = LibraryService(current_user).log_progress(book_id, data.get("current_page"))
    return jsonify(book=book.to_dict(), pages_logged=pages)


@bp.post("/books/<int:book_id>/cover")
@login_required
def book_cover(book_id):
    """Find a cover for a book that has none yet (Open Library -> Google Books -> ISBN covers).
    Called lazily by the pages so covers appear without a manual 'fetch'."""
    from app.extensions import db
    book = LibraryService(current_user).get(book_id)
    if not book.cover_local and book.metadata_status in ("pending", "error"):
        current_app.metadata_service().enrich(book)
        db.session.commit()
    return jsonify(cover=book.cover_src, status=book.metadata_status)


@bp.get("/metadata/search")
@login_required
def metadata_search():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        raise ValidationError("Type at least 2 characters.")
    try:
        results = current_app.metadata_service().discover(q, limit=8)
    except MetadataProviderError as err:
        return jsonify(error="Book APIs unreachable: " + err.message, results=[]), 502
    from app.domain.text import normalize_for_search
    owned = {normalize_for_search(b.title) for b in LibraryService(current_user).all()}
    return jsonify(results=[dict(r.to_dict(), owned=normalize_for_search(r.title) in owned) for r in results])


@bp.get("/stats")
@login_required
def stats():
    s = ReadingStatistics(current_user)
    return jsonify(counts=s.status_counts(), goal=s.goal(), streaks=s.streaks(), pace=s.pace(),
                   pages_per_month=s.pages_per_month(), categories=s.category_breakdown(),
                   languages=s.language_breakdown(), average_rating=s.average_rating())
