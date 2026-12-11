from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user

from app.errors import AppError, ValidationError
from app.extensions import db
from app.domain.reading_status import ReadingStatus
from app.services.library_service import LibraryService
from app.services.statistics import ReadingStatistics
from app.services.auth_service import AuthService

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    return redirect(url_for("main.dashboard") if current_user.is_authenticated else url_for("auth.login"))


@bp.route("/home")
@login_required
def dashboard():
    lib = LibraryService(current_user)
    stats = ReadingStatistics(current_user)
    reading = lib.by_status(ReadingStatus.READING)
    return render_template(
        "dashboard.html",
        reading=reading,
        etas={b.id: stats.eta_for(b) for b in reading},
        recent=lib.search(sort="recent")[:12],
        shelves=lib.categories()[:6],
        counts=stats.status_counts(),
        goal=stats.goal(),
        streak=stats.streaks(),
        pace=stats.pace(),
        recently_finished=sorted(stats.finished_books(), key=lambda b: b.finished_at, reverse=True)[:5],
        loans=lib.active_loans()[:4],
        week=stats.heatmap(weeks=1)[0],
        total=stats.total_books,
        today=stats.today,
    )


@bp.route("/stats")
@login_required
def stats():
    s = ReadingStatistics(current_user)
    return render_template("stats.html", goal=s.goal(), counts=s.status_counts(), total=s.total_books,
                           finished_months=s.books_finished_per_month(), categories=s.category_breakdown(),
                           avg_rating=s.average_rating(), top_rated=s.top_rated(), today=s.today)


@bp.route("/lending")
@login_required
def lending():
    from datetime import date
    lib = LibraryService(current_user)
    return render_template("lending.html", loans=lib.active_loans(), today=date.today(),
                           books=[b for b in lib.search(sort="title") if not b.active_loan])


@bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        try:
            action = request.form.get("action")
            if action == "account":
                name = " ".join(request.form.get("full_name", "").split())
                if not name:
                    raise ValidationError("Name cannot be empty.")
                AuthService.update_contact(current_user, request.form.get("email"), request.form.get("phone"))
                current_user.full_name = name
                db.session.commit()
                flash("Account details saved.", "success")
            elif action == "profile":
                goal = int(request.form.get("yearly_goal") or 0)
                if not 1 <= goal <= 500:
                    raise ValidationError("Yearly goal must be between 1 and 500 books.")
                current_user.yearly_goal = goal
                current_user.favourite_quote = request.form.get("favourite_quote", "").strip()[:255]
                db.session.commit()
                flash("Profile saved.", "success")
            elif action == "password":
                if not current_user.check_password(request.form.get("current", "")):
                    raise ValidationError("Current password is incorrect.")
                if request.form.get("new") != request.form.get("confirm"):
                    raise ValidationError("New passwords do not match.")
                AuthService.validate_password(request.form.get("new"))
                current_user.set_password(request.form.get("new"))
                db.session.commit()
                flash("Password changed.", "success")
        except ValueError:
            flash("Yearly goal must be a number.", "error")
        except AppError as err:
            db.session.rollback()
            flash(err.message, "error")
        return redirect(url_for("main.settings"))
    return render_template("settings.html")
