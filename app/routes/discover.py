from flask import Blueprint, render_template, request, current_app
from flask_login import login_required, current_user

from app.errors import MetadataProviderError
from app.services.library_service import LibraryService
from app.services.statistics import ReadingStatistics
from app.domain.text import normalize_for_search

bp = Blueprint("discover", __name__)

SUBJECT_QUERIES = {
    "Psychology": "subject:psychology", "Economics": "subject:economics", "History": "subject:history",
    "Philosophy": "subject:philosophy", "Literature": "subject:fiction", "Finance": "subject:finance",
    "Ecology": "subject:ecology", "Spiritualism": "subject:spirituality", "Sociology": "subject:sociology",
}


@bp.route("/discover")
@login_required
def discover():
    """Search the external APIs for new books, plus personalised suggestions
    based on the reader's favourite subjects and authors."""
    svc = current_app.metadata_service()
    lib = LibraryService(current_user)
    owned = {normalize_for_search(b.title) for b in lib.all()}
    query = request.args.get("q", "").strip()
    results, error, sections, in_library = [], None, [], []
    try:
        if query:
            # one search box for everything: your own shelves first, then new books from the APIs
            in_library = lib.search(query, sort="title")
            results = [m for m in svc.discover(query, limit=24) if normalize_for_search(m.title) not in owned]
            results = sorted(results, key=lambda m: not m.cover_url)[:18]     # books with a cover first
        else:
            stats = ReadingStatistics(current_user)
            for cat, _ in stats.category_breakdown(only_read=True)[:2] or stats.category_breakdown()[:2]:
                q = SUBJECT_QUERIES.get(cat, cat)
                q = q.replace("subject:", "") if "subject:" in q else q
                sections.append((f"Because you read {cat}", svc.discover(q + " books", limit=8)))
            authors = stats.top_authors(2)
            if authors:
                sections.append((f"More from {authors[0][0]}", svc.discover(authors[0][0], limit=8)))
    except MetadataProviderError as err:
        error = ("We couldn't reach the book APIs (Open Library / Google Books / Tiki). "
                 "Check your internet connection and try again. Details: " + err.message)
    mark = lambda items: [(m, normalize_for_search(m.title) in owned) for m in items]
    return render_template("discover.html", query=query, results=mark(results), in_library=in_library,
                           sections=[(t, mark(items)) for t, items in sections if items], error=error)
