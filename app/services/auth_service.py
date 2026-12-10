"""Account registration / login / password reset."""
import re
import secrets
from app.clock import utcnow
from datetime import datetime, timedelta

from app.errors import AuthError, ValidationError
from app.extensions import db
from app.models import User, PasswordResetToken

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")


class AuthService:
    @staticmethod
    def normalize_phone(phone):
        digits = re.sub(r"\D", "", phone or "")
        if digits.startswith("84") and len(digits) >= 11:
            digits = "0" + digits[2:]
        return digits or None

    @classmethod
    def validate_password(cls, password):
        if len(password or "") < 8:
            raise ValidationError("Password must be at least 8 characters.")
        if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
            raise ValidationError("Password must contain letters and numbers.")

    @classmethod
    def register(cls, full_name, email, password, phone=None):
        full_name = " ".join((full_name or "").split())
        email = (email or "").strip().lower()
        phone = cls.normalize_phone(phone)
        if not full_name:
            raise ValidationError("Please enter your name.")
        if not EMAIL_RE.match(email):
            raise ValidationError("Please enter a valid email address.")
        if phone and not re.fullmatch(r"0\d{9,10}", phone):
            raise ValidationError("Phone number must have 10-11 digits (e.g. 0901234567).")
        cls.validate_password(password)
        if User.query.filter_by(email=email).first():
            raise ValidationError("An account with this email already exists.")
        if phone and User.query.filter_by(phone=phone).first():
            raise ValidationError("An account with this phone number already exists.")
        user = User(full_name=full_name, email=email, phone=phone)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user

    @classmethod
    def find_by_identifier(cls, identifier):
        identifier = (identifier or "").strip()
        if "@" in identifier:
            return User.query.filter_by(email=identifier.lower()).first()
        phone = cls.normalize_phone(identifier)
        return User.query.filter_by(phone=phone).first() if phone else None

    @classmethod
    def authenticate(cls, identifier, password):
        user = cls.find_by_identifier(identifier)
        if not user or not user.check_password(password or ""):
            # same message for both cases: do not reveal which accounts exist
            raise AuthError("Incorrect email/phone or password.")
        return user

    @classmethod
    def create_reset_token(cls, identifier, max_age=3600):
        user = cls.find_by_identifier(identifier)
        if not user:
            return None
        token = secrets.token_urlsafe(32)
        db.session.add(PasswordResetToken(user_id=user.id, token=token,
                                          expires_at=utcnow() + timedelta(seconds=max_age)))
        db.session.commit()
        return token

    @classmethod
    def reset_password(cls, token, new_password):
        rec = PasswordResetToken.query.filter_by(token=token, used=False).first()
        if not rec or rec.expires_at < utcnow():
            raise AuthError("This reset link is invalid or has expired.")
        cls.validate_password(new_password)
        user = db.session.get(User, rec.user_id)
        user.set_password(new_password)
        rec.used = True
        db.session.commit()
        return user
