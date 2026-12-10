"""Common data model + abstract provider (Ch7 design: interface specification).

Every external API returns data in its own shape. Providers translate ("normalise")
that shape into one BookMetadata object, so the rest of the app never depends on a
particular API - adding a new API only means adding a new subclass (polymorphism, Lab 6).
"""
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict


@dataclass
class BookMetadata:
    title: str
    authors: list = field(default_factory=list)
    year: int | None = None
    isbn: str | None = None
    publisher: str | None = None
    description: str | None = None
    page_count: int | None = None
    categories: list = field(default_factory=list)
    language: str | None = None
    cover_url: str | None = None
    source: str = ""
    external_id: str | None = None
    link: str | None = None
    average_rating: float | None = None

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    @property
    def authors_text(self):
        return ", ".join(self.authors)


class Normalizer:
    """Static helpers shared by all providers."""

    LANG = {"en": "English", "eng": "English", "vi": "Tiếng Việt", "vie": "Tiếng Việt",
            "fr": "French", "fre": "French", "de": "German", "ger": "German", "ja": "Japanese", "jpn": "Japanese"}

    @staticmethod
    def year(value):
        if value is None:
            return None
        m = re.search(r"(1[5-9]\d\d|20\d\d)", str(value))
        return int(m.group(1)) if m else None

    @staticmethod
    def isbn(candidates):
        """Prefer ISBN-13, then ISBN-10; strip dashes."""
        cleaned = [re.sub(r"[^0-9Xx]", "", c or "") for c in candidates or []]
        for c in cleaned:
            if len(c) == 13:
                return c
        for c in cleaned:
            if len(c) == 10:
                return c
        return None

    @staticmethod
    def https(url):
        if not url:
            return None
        return url.replace("http://", "https://", 1)

    @classmethod
    def language(cls, code):
        if not code:
            return None
        return cls.LANG.get(str(code).lower(), str(code))

    @staticmethod
    def positive_int(value):
        try:
            v = int(value)
            return v if v > 0 else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def text(value, limit=None):
        if not value:
            return None
        if isinstance(value, dict):          # Open Library sometimes returns {"type":..,"value":..}
            value = value.get("value")
        value = re.sub(r"<[^>]+>", "", str(value)).strip()   # drop HTML tags
        return value[:limit] if limit else value


class MetadataProvider(ABC):
    name = "abstract"

    def __init__(self, http_client):
        self.http = http_client

    @abstractmethod
    def search(self, title, author=None, limit=5):
        """Return a list[BookMetadata]; raise MetadataProviderError on failure."""

    @abstractmethod
    def search_free_text(self, query, limit=12):
        """Discovery search by any text (title, author, subject...)."""
