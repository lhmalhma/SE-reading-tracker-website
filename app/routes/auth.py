from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_user, logout_user, login_required, current_user

from app.errors import AppError
from app.services.auth_service import AuthService
from app.services.mail_service import MailService

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    identifier = ""
    if request.method == "POST":
        identifier = request.form.get("identifier", "")
        try:
            user = AuthService.authenticate(identifier, request.form.get("password"))
            login_user(user, remember=bool(request.form.get("remember")))
            flash(f"Welcome back, {user.full_name}!", "success")
            nxt = request.args.get("next")
            return redirect(nxt if nxt and nxt.startswith("/") else url_for("main.dashboard"))
        except AppError as err:
            flash(err.message, "error")
    return render_template("auth/login.html", identifier=identifier)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    form = request.form
    if request.method == "POST":
        try:
            if form.get("password") != form.get("confirm"):
                raise AppError("Passwords do not match.")
            user = AuthService.register(form.get("full_name"), form.get("email"), form.get("password"), form.get("phone"))
            login_user(user)
            flash("Your account is ready. Add your first book!", "success")
            return redirect(url_for("main.dashboard"))
        except AppError as err:
            flash(err.message, "error")
    return render_template("auth/register.html", form=form)


@bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    reset_link = None
    if request.method == "POST":
        max_age = current_app.config["RESET_TOKEN_MAX_AGE"]
        user, token = AuthService.create_reset_token(request.form.get("identifier"), max_age)
        # Same message whether or not the account exists, so the form can't be used to probe accounts.
        flash("If an account exists for that email/phone, we've sent a reset link to its email address.", "info")
        if token:
            link = url_for("auth.reset_password", token=token, _external=True)
            mailer = MailService(current_app.config)
            if not mailer.send_password_reset(user, link, max_age // 60):
                if mailer.enabled:
                    current_app.logger.warning("reset e-mail to %s failed", user.email)
                else:
                    # Prototype mode (no MAIL_SERVER configured): show the link and print it in the console.
                    reset_link = link
                    print(f"[password reset] {link}")
    return render_template("auth/forgot.html", reset_link=reset_link)


@bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    if request.method == "POST":
        try:
            if request.form.get("password") != request.form.get("confirm"):
                raise AppError("Passwords do not match.")
            AuthService.reset_password(token, request.form.get("password"))
            flash("Password updated - you can sign in now.", "success")
            return redirect(url_for("auth.login"))
        except AppError as err:
            flash(err.message, "error")
    return render_template("auth/reset.html", token=token)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))
