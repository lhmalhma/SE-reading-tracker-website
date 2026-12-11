"""Application factory (Flask). Architecture = MVC / layered (Ch6):

    Presentation  : app/routes/*  + app/templates/*   (Controllers + Views)
    Business logic: app/services/* + app/domain/*      (LibraryService, ReadingStatistics, ...)
    Integration   : app/services/metadata/*            (Open Library, Google Books)
    Persistence   : app/models.py  (SQLAlchemy -> SQLite)
"""
from datetime import date
import os
import secrets

from flask import Flask, jsonify, render_template, request, session, abort, flash, redirect

from config import Config
from app.extensions import db, login_manager
from app.errors import AppError


def create_app(config_class=Config):
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(config_class)
    os.makedirs(os.path.join(os.path.dirname(os.path.dirname(__file__)), "instance"), exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    from app.models import User

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from app.services.metadata import MetadataService
    app.extensions["metadata"] = None

    def metadata_service():
        if app.extensions["metadata"] is None:
            app.extensions["metadata"] = MetadataService.from_config(app.config)
        return app.extensions["metadata"]
    app.metadata_service = metadata_service

    # ---------- blueprints ----------
    from app.routes.auth import bp as auth_bp
    from app.routes.main import bp as main_bp
    from app.routes.books import bp as books_bp
    from app.routes.discover import bp as discover_bp
    from app.routes.api import bp as api_bp
    for bp in (auth_bp, main_bp, books_bp, discover_bp, api_bp):
        app.register_blueprint(bp)

    # ---------- CSRF protection (simple synchroniser token) ----------
    def csrf_token():
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_urlsafe(24)
        return session["_csrf"]
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def check_csrf():
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and app.config.get("WTF_CSRF_ENABLED", True):
            sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
            if not sent or sent != session.get("_csrf"):
                if request.path.startswith("/api/"):
                    return jsonify(error="Missing or invalid CSRF token"), 400
                flash("Your session expired, please try again.", "error")
                return redirect(request.referrer or "/")

    # ---------- template helpers ----------
    from app.domain.reading_status import ReadingStatus

    # A Christmas cat sticker next to each page heading (every page except sign-in)
    PAGE_CATS = {"main.dashboard": "tree", "books.library": "giftbox", "discover.discover": "elf",
                 "main.stats": "scarf", "main.lending": "bow", "main.settings": "antlers",
                 "books.detail": "reindeer", "books.edit": "grinch", "books.import_csv": "santa",
                 "auth.register": "elf", "auth.forgot_password": "santa", "auth.reset_password": "bow"}

    def page_cat():
        if request.endpoint == "auth.login":
            return None
        return "/static/img/cats/%s.png" % PAGE_CATS.get(request.endpoint, "xmastree")

    @app.context_processor
    def inject():
        return {"ReadingStatus": ReadingStatus, "current_year": date.today().year, "page_cat": page_cat,
                "contact": {"email": app.config.get("CONTACT_EMAIL", ""), "phone": app.config.get("CONTACT_PHONE", ""),
                            "address": app.config.get("CONTACT_ADDRESS", "")}}

    @app.template_filter("cover_bg")
    def cover_bg(title):
        """Deterministic gradient for books without a cover image."""
        palette = [("#1f5f5b", "#0f2e2c"), ("#7a5c12", "#3b2c08"), ("#264653", "#14262d"),
                   ("#5b3a6b", "#2c1c34"), ("#6b2f2f", "#341616"), ("#2f5d3a", "#16301c")]
        a, b = palette[sum(map(ord, title or "")) % len(palette)]
        return f"linear-gradient(160deg,{a},{b})"

    # ---------- error handling ----------
    @app.errorhandler(AppError)
    def handle_app_error(err):
        if request.path.startswith("/api/"):
            return jsonify(error=err.message), err.status_code
        flash(err.message, "error")
        return redirect(request.referrer or "/")

    @app.errorhandler(404)
    def not_found(_):
        if request.path.startswith("/api/"):
            return jsonify(error="Not found"), 404
        return render_template("errors/error.html", code=404, message="We couldn't find that page."), 404

    @app.errorhandler(500)
    def server_error(_):
        db.session.rollback()
        if request.path.startswith("/api/"):
            return jsonify(error="Internal server error"), 500
        return render_template("errors/error.html", code=500, message="Something went wrong on our side."), 500

    with app.app_context():
        db.create_all()
        # one-off data fix: languages are stored in English ("Vietnamese", not "Tiếng Việt")
        from app.models import Book
        if Book.query.filter_by(language="Tiếng Việt").update({"language": "Vietnamese"}):
            db.session.commit()
    return app
