import csv
import io
from datetime import date

from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, Response
from flask_login import login_required, current_user

from app.errors import AppError, ValidationError
from app.extensions import db
from app.domain.reading_status import ReadingStatus
from app.services.library_service import LibraryService
from app.services.statistics import ReadingStatistics
from app.services.csv_importer import CsvBookImporter

bp = Blueprint("books", __name__)

FORM_FIELDS = ("title", "authors", "category", "subcategory", "language", "year", "keywords", "isbn",
               "publisher", "description", "page_count", "cover_url", "status", "current_page", "rating", "review")


def _parse_date(value):
    """'YYYY-MM-DD' from an <input type=date>; empty means today."""
    if not (value or "").strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise ValidationError("Please enter a valid date.")


def _form_data():
    return {k: request.form.get(k) for k in FORM_FIELDS if k in request.form}


@bp.route("/library")
@login_required
def library():
    lib = LibraryService(current_user)
    args = request.args
    books = lib.search(args.get("q", ""), args.get("status") or None, args.get("category") or None,
                       args.get("language") or None, args.get("sort", "recent"), bool(args.get("fav")))
    return render_template("library/list.html", books=books, categories=lib.categories(),
                           languages=lib.languages(), args=args, total=current_user.books.count())


@bp.route("/books/new", methods=["GET", "POST"])
@login_required
def new_book():
    """Adding happens from the Discover page (search result -> "+ Add" dialog -> POST here)."""
    if request.method == "GET":
        return redirect(url_for("discover.discover", q=request.args.get("title", "")) if request.args.get("title")
                        else url_for("discover.discover"))
    nxt = request.form.get("next") or ""
    back = nxt if nxt.startswith("/") and not nxt.startswith("//") else None
    try:
        book = LibraryService(current_user).add(_form_data())
        # enrich missing fields (cover, pages...) from the external API - never fails the request
        if current_app.config["ENABLE_EXTERNAL_API"]:
            current_app.metadata_service().enrich(book)
            db.session.commit()
        flash(f"Added '{book.title}' to your library.", "success")
        return redirect(back or url_for("books.detail", book_id=book.id))
    except AppError as err:
        db.session.rollback()
        flash(err.message, "error")
        return redirect(back or url_for("discover.discover"))


@bp.route("/books/<int:book_id>")
@login_required
def detail(book_id):
    book = LibraryService(current_user).get(book_id)
    stats = ReadingStatistics(current_user)
    return render_template("library/detail.html", book=book, eta=stats.eta_for(book), today=date.today(),
                           sessions=list(reversed(book.sessions))[:10])


@bp.route("/books/<int:book_id>/edit", methods=["GET", "POST"])
@login_required
def edit(book_id):
    lib = LibraryService(current_user)
    book = lib.get(book_id)
    if request.method == "POST":
        try:
            lib.update(book_id, _form_data())
            flash("Book updated.", "success")
            return redirect(url_for("books.detail", book_id=book_id))
        except AppError as err:
            db.session.rollback()
            flash(err.message, "error")
            return render_template("library/form.html", book=book, form=request.form)
    return render_template("library/form.html", book=book, form={})


@bp.route("/books/<int:book_id>/delete", methods=["POST"])
@login_required
def delete(book_id):
    title = LibraryService(current_user).delete(book_id)
    flash(f"Deleted '{title}'.", "success")
    return redirect(url_for("books.library"))


@bp.route("/books/<int:book_id>/progress", methods=["POST"])
@login_required
def progress(book_id):
    book, pages = LibraryService(current_user).log_progress(
        book_id, request.form.get("current_page"), note=request.form.get("note"))
    msg = f"Logged {pages} pages." if pages else "Progress saved."
    if book.status == ReadingStatus.FINISHED.value:
        msg = f"Congratulations - you finished '{book.title}'! Don't forget to rate it."
    flash(msg, "success")
    return redirect(request.referrer or url_for("books.detail", book_id=book_id))


@bp.route("/books/<int:book_id>/status", methods=["POST"])
@login_required
def status(book_id):
    book = LibraryService(current_user).change_status(book_id, request.form.get("status"))
    flash(f"Moved to '{book.status_enum.label}'.", "success")
    return redirect(request.referrer or url_for("books.detail", book_id=book_id))


@bp.route("/books/<int:book_id>/rate", methods=["POST"])
@login_required
def rate(book_id):
    LibraryService(current_user).rate(book_id, request.form.get("rating"), request.form.get("review"))
    flash("Rating saved.", "success")
    return redirect(request.referrer or url_for("books.detail", book_id=book_id))


@bp.route("/books/<int:book_id>/favourite", methods=["POST"])
@login_required
def favourite(book_id):
    LibraryService(current_user).toggle_favourite(book_id)
    return redirect(request.referrer or url_for("books.detail", book_id=book_id))


@bp.route("/books/<int:book_id>/lend", methods=["POST"])
@login_required
def lend(book_id):
    rec = LibraryService(current_user).lend(book_id, request.form.get("borrower_name"),
                                            request.form.get("borrower_email"),
                                            _parse_date(request.form.get("lent_on")))
    flash(f"Lent to {rec.borrower_name}.", "success")
    return redirect(request.referrer or url_for("main.lending"))


@bp.route("/books/<int:book_id>/return", methods=["POST"])
@login_required
def return_book(book_id):
    LibraryService(current_user).return_book(book_id)
    flash("Marked as returned.", "success")
    return redirect(request.referrer or url_for("main.lending"))


@bp.route("/books/<int:book_id>/refresh", methods=["POST"])
@login_required
def refresh_metadata(book_id):
    book = LibraryService(current_user).get(book_id)
    status = current_app.metadata_service().enrich(book, overwrite=True)
    db.session.commit()
    messages = {"ok": ("Metadata and cover updated from " + (book.external_source or "API") + ".", "success"),
                "not_found": ("No matching book found in Open Library or Google Books.", "info"),
                "error": ("Book APIs are unreachable right now - your data is unchanged. Try again later.", "error")}
    flash(*messages[status])
    return redirect(url_for("books.detail", book_id=book_id))


@bp.route("/import", methods=["GET", "POST"])
@login_required
def import_csv():
    if request.method == "POST":
        f = request.files.get("file")
        if not f or not f.filename.lower().endswith(".csv"):
            flash("Please choose a .csv file.", "error")
            return redirect(url_for("books.import_csv"))
        result = CsvBookImporter(current_user).import_bytes(f.read())
        flash(result.summary(), "success")
        if request.form.get("enrich") and current_app.config["ENABLE_EXTERNAL_API"]:
            svc = current_app.metadata_service()
            for book in result.books[:25]:          # keep the request short; rest via "Refresh"
                svc.enrich(book)
            db.session.commit()
        return redirect(url_for("books.library"))
    return render_template("library/import.html")


@bp.route("/library/fetch-covers", methods=["POST"])
@login_required
def fetch_missing_covers():
    """Bulk enrichment: fetch metadata/covers for up to 20 books that don't have them yet."""
    svc = current_app.metadata_service()
    todo = [b for b in current_user.books.all() if not b.cover_local][:20]
    results = {"ok": 0, "not_found": 0, "error": 0}
    for book in todo:
        results[svc.enrich(book)] += 1
    db.session.commit()
    remaining = len([b for b in current_user.books.all() if not b.cover_local])
    flash(f"Updated {results['ok']} books, {results['not_found']} not found, {results['error']} failed "
          f"(API unreachable). {remaining} books still without a cover.", "success" if results["ok"] else "info")
    return redirect(url_for("books.library"))


EXPORT_COLUMNS = ("title", "authors", "category", "subcategory", "language", "year", "isbn", "publisher",
                  "page_count", "status", "current_page", "rating", "review", "keywords")


@bp.route("/export")
@login_required
def export_csv():
    """Download the whole library as a UTF-8 CSV (opens correctly in Excel thanks to the BOM)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(EXPORT_COLUMNS)
    for b in LibraryService(current_user).search(sort="title"):
        writer.writerow(["" if getattr(b, c) is None else getattr(b, c) for c in EXPORT_COLUMNS])
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=garden-of-words-{date.today()}.csv"})
