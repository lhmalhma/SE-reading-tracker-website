import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app          # noqa: E402
from app.extensions import db       # noqa: E402
from config import TestConfig       # noqa: E402
from app.services.auth_service import AuthService  # noqa: E402


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def user(app):
    return AuthService.register("Minh Anh", "ma@test.com", "Password1", "0901234567")


@pytest.fixture
def other_user(app):
    return AuthService.register("Other", "other@test.com", "Password1", "0907654321")


@pytest.fixture
def client(app, user):
    c = app.test_client()
    c.post("/login", data={"identifier": "ma@test.com", "password": "Password1"})
    return c


class FakeHttp:
    """Test double for HttpClient: returns canned JSON or raises."""
    def __init__(self, responses=None, error=None):
        self.responses = responses or {}
        self.error = error
        self.calls = []

    def get_json(self, url, params=None):
        self.calls.append((url, params))
        if self.error:
            raise self.error
        for key, value in self.responses.items():
            if key in url:
                return value
        return {}

    def get_bytes(self, url, max_bytes=0):
        return b"x" * 5000, "image/jpeg"
