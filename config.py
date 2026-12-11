"""Application configuration (one class per environment - Strategy-like config selection)."""
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "instance", "library.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # External metadata APIs
    GOOGLE_BOOKS_API_KEY = os.environ.get("GOOGLE_BOOKS_API_KEY", "")  # optional
    HTTP_TIMEOUT_SECONDS = 8
    HTTP_MAX_RETRIES = 2
    METADATA_CACHE_DAYS = 30
    COVER_CACHE_DIR = os.path.join(BASE_DIR, "app", "static", "covers")
    DOWNLOAD_COVERS = True          # save cover images locally (offline-friendly cache)
    ENABLE_EXTERNAL_API = os.environ.get("ENABLE_EXTERNAL_API", "1") == "1"

    # "Contact us" details shown in the footer of every page
    CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "hello@gardenofwords.com")
    CONTACT_PHONE = os.environ.get("CONTACT_PHONE", "0941 234 567")
    CONTACT_ADDRESS = os.environ.get("CONTACT_ADDRESS", "Linh Xuan Ward, Ho Chi Minh City, Vietnam")

    # Outgoing e-mail (password reset links). Leave MAIL_SERVER empty for prototype mode.
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "1") == "1"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_SENDER = os.environ.get("MAIL_SENDER", "")

    # Business rules
    LENDING_OVERDUE_DAYS = 30
    DEFAULT_YEARLY_GOAL = 24
    RESET_TOKEN_MAX_AGE = 3600       # seconds


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    ENABLE_EXTERNAL_API = False
    DOWNLOAD_COVERS = False
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test"
    MAIL_SERVER = ""
