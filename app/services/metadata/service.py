"""MetadataService - the façade the rest of the app talks to.

Responsibilities
  * Chain of providers (Open Library first, Google Books as fallback)
  * Cache every API answer in the database (ApiCache) with a time-to-live
  * Pick the best match using a similarity score (title + author)
  * Enrich a Book with metadata and download/cache its cover image
  * Never crash the web page: errors are logged and reported as a status
"""
import json
import logging
import os
import re
from app.clock import utcnow
from datetime import datetime, timedelta

from app.errors import MetadataProviderError
from app.extensions import db
from app.models import ApiCache
from app.domain.text import clean_title, similarity, split_authors, strip_accents, normalize_for_search
from .base import BookMetadata
from .http import HttpClient
from .open_library import OpenLibraryProvider
from .google_books import GoogleBooksProvider
from .tiki import TikiProvider
from .goodreads import GoodreadsCovers

log = logging.getLogger(__name__)


class MetadataCache:
    def __init__(self, ttl_days=30):
        self.ttl = timedelta(days=ttl_days)

    def get(self, key):
        row = ApiCache.query.filter_by(cache_key=key).first()
        if row and utcnow() - row.fetched_at < self.ttl:
            return [BookMetadata.from_dict(d) for d in json.loads(row.payload)]
        return None

    def put(self, key, results):
        row = ApiCache.query.filter_by(cache_key=key).first() or ApiCache(cache_key=key)
        row.payload = json.dumps([r.to_dict() for r in results], ensure_ascii=False)
        row.fetched_at = utcnow()
        db.session.add(row)
        db.session.commit()


class MetadataService:
    MATCH_THRESHOLD = 0.34
    # Cover images known to be wrong upstream (e.g. a phone screenshot uploaded to Open Library).
    COVER_BLOCKLIST = ("covers.openlibrary.org/b/id/14813487-",)

    def __init__(self, providers, cache, cover_dir=None, download_covers=True, enabled=True, http=None,
                 cover_sources=None):
        self.providers = providers
        self.cover_sources = cover_sources or []     # extra cover-only sources (e.g. Goodreads)
        self.cache = cache
        self.cover_dir = cover_dir
        self.download_covers = download_covers
        self.enabled = enabled
        self.http = http
        self._down_until = {}          # circuit breaker: provider name -> datetime
        self.breaker_seconds = 120

    # ---------- factory -------------------------------------------------
    @classmethod
    def from_config(cls, config):
        http = HttpClient(timeout=config["HTTP_TIMEOUT_SECONDS"], max_retries=config["HTTP_MAX_RETRIES"])
        providers = [OpenLibraryProvider(http), GoogleBooksProvider(http, config.get("GOOGLE_BOOKS_API_KEY", "")),
                     TikiProvider(http)]
        return cls(providers, MetadataCache(config["METADATA_CACHE_DAYS"]), config["COVER_CACHE_DIR"],
                   config["DOWNLOAD_COVERS"], config["ENABLE_EXTERNAL_API"], http,
                   cover_sources=[GoodreadsCovers(http)])

    # ---------- low level: cached call ----------------------------------
    def _cached(self, provider, method, *args, **kwargs):
        key = f"{provider.name}:{method}:" + "|".join(str(a) for a in args) + json.dumps(kwargs, sort_keys=True)
        key = key[:400]
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        if not self.enabled:
            raise MetadataProviderError("External API disabled (offline mode)")
        # Circuit breaker: after a network failure, skip this provider for a while instead of
        # making every request wait for timeouts again.
        until = self._down_until.get(provider.name)
        if until and utcnow() < until:
            raise MetadataProviderError(f"{provider.name} temporarily skipped after recent failures")
        try:
            results = getattr(provider, method)(*args, **kwargs)
        except MetadataProviderError:
            self._down_until[provider.name] = utcnow() + timedelta(seconds=self.breaker_seconds)
            raise
        self._down_until.pop(provider.name, None)
        self.cache.put(key, results)
        return results

    # ---------- matching -------------------------------------------------
    @staticmethod
    def candidate_queries(title, author=None, hint=None):
        """Build several (title, author) queries, most specific first.
        e.g. 'Tư duy nhanh và chậm (Thinking Fast and Slow)' also tries 'Thinking Fast and Slow'."""
        first_author = (split_authors(author) or [None])[0]
        surname = first_author.split()[-1] if first_author else None
        queries = []
        if hint:
            h_title, _, h_author = hint.partition("|")
            queries.append((h_title.strip(), h_author.strip() or surname))
        t = clean_title(title)
        queries.append((t, surname))
        inner = re.search(r"\(([^)]+)\)", t)
        if inner:
            queries.append((inner.group(1), surname))
        for sep in (" - ", ": "):
            if sep in t:
                queries.append((t.split(sep)[0], surname))
        seen, unique = set(), []
        for q in queries:
            if q[0] and q not in seen:
                seen.add(q)
                unique.append(q)
        return unique

    @staticmethod
    def score(meta, title, author):
        s = similarity(meta.title, title)
        # containment bonus ("Debt" vs "Debt: The First 5000 Years")
        a, b = strip_accents(meta.title).lower(), strip_accents(title).lower()
        if a and b and (a in b or b in a):
            s = max(s, 0.6)
        if author:
            surname = strip_accents(author.split()[-1]).lower()
            if any(surname in strip_accents(x).lower() for x in meta.authors):
                s += 0.35
        if meta.cover_url:
            s += 0.05
        return s

    def lookup(self, title, author=None, hint=None):
        """Return the best BookMetadata or None. Raises MetadataProviderError only if
        *every* provider failed (so the caller can tell 'not found' from 'API down')."""
        errors, best, best_score = [], None, 0.0
        matchers = [p for p in self.providers if getattr(p, "use_for_matching", True)]
        for q_title, q_author in self.candidate_queries(title, author, hint):
            for provider in matchers:
                try:
                    results = self._cached(provider, "search", q_title, q_author, limit=5)
                except MetadataProviderError as exc:
                    errors.append(f"{provider.name}: {exc.message}")
                    log.info("metadata lookup failed: %s", exc.message)
                    continue
                for meta in results:
                    sc = self.score(meta, q_title, q_author)
                    if sc > best_score:
                        best, best_score = meta, sc
                if best and best_score >= 0.9 and best.cover_url:
                    return best
        if best and best_score >= self.MATCH_THRESHOLD:
            return best
        attempts = len(self.candidate_queries(title, author, hint)) * len(matchers)
        if errors and len(errors) >= attempts:
            raise MetadataProviderError("All metadata providers failed: " + "; ".join(errors[:3]))
        return None

    def discover(self, query, limit=12):
        """Free-text search for the Discover page. Falls back provider by provider."""
        last_error = None
        for provider in self.providers:
            try:
                results = self._cached(provider, "search_free_text", query, limit=limit)
                if results:
                    return results
            except MetadataProviderError as exc:
                last_error = exc
        if last_error:
            raise last_error
        return []

    # ---------- enrichment ----------------------------------------------
    def enrich(self, book, overwrite=False):
        """Fill a Book with external metadata. Returns the new metadata_status."""
        try:
            meta = self.lookup(book.title, book.authors, book.search_hint)
        except MetadataProviderError:
            book.metadata_status = "error"
            return book.metadata_status
        if not meta:
            # No catalogue match, but an ISBN or a looser search may still lead to a cover image.
            found = self.cover_from_isbn(book) or self.cover_from_free_text(book)
            book.metadata_status = "ok" if found else "not_found"
            return book.metadata_status
        self.apply(book, meta, overwrite)
        if not book.cover_local and not meta.cover_url:
            self.cover_from_isbn(book) or self.cover_from_free_text(book)
        book.metadata_status = "ok"
        return book.metadata_status

    def cover_from_free_text(self, book):
        """Last resort for covers: plain-text searches ('title author', then 'title' alone) on every
        provider - Open Library, Google Books and Tiki (Vietnamese editions) - keeping only close matches."""
        if not (book.id and self.download_covers):
            return False
        title = clean_title(book.title)
        author = (split_authors(book.authors) or [""])[0]
        queries = [f"{title} {author}".strip(), title] if author else [title]
        targets = [(title, author)]
        if book.search_hint:                                 # English original of a translated title
            h_title, _, h_author = book.search_hint.partition("|")
            if h_title.strip():
                queries.append(f"{h_title.strip()} {h_author.strip()}".strip())
                targets.append((h_title.strip(), author or h_author.strip()))
        for query in dict.fromkeys(queries):
            for provider in self.providers + self.cover_sources:
                try:
                    results = self._cached(provider, "search_free_text", query, limit=10)
                except MetadataProviderError:
                    continue
                scored = sorted(((max(self.cover_match(r, t, a) for t, a in targets), r)
                                 for r in results if r.cover_url), key=lambda x: -x[0])
                for sc, meta in scored[:2]:
                    if sc < 0.6:
                        break
                    name = self.cache_cover(meta.cover_url, f"book_{book.id}")
                    if name:
                        book.cover_local, book.cover_url = name, meta.cover_url
                        return True
        return False

    @staticmethod
    def cover_match(meta, title, author):
        """How sure are we that this search result is the same book? (0..~1.3)"""
        a, b = normalize_for_search(meta.title), normalize_for_search(title)
        s = similarity(meta.title, title)
        if a and b and (a.startswith(b) or b.startswith(a)) and min(len(a), len(b)) >= 0.5 * max(len(a), len(b)):
            s = max(s, 0.75)
        if author and meta.authors:
            surname = strip_accents(author.split()[-1]).lower()
            if any(surname in strip_accents(x).lower() for x in meta.authors):
                s += 0.3
            else:
                s -= 0.2
        return s

    # ---------- covers by ISBN (ISBN -> publisher record -> cover) ----------
    @staticmethod
    def isbn10(isbn):
        """Convert a 978-prefixed ISBN-13 to ISBN-10 (Amazon image URLs use ISBN-10)."""
        isbn = re.sub(r"[^0-9Xx]", "", isbn or "").upper()
        if len(isbn) == 10:
            return isbn
        if len(isbn) != 13 or not isbn.startswith("978"):
            return None
        core = isbn[3:12]
        total = sum((10 - i) * int(d) for i, d in enumerate(core))
        check = (11 - total % 11) % 11
        return core + ("X" if check == 10 else str(check))

    @classmethod
    def isbn_cover_urls(cls, isbn):
        isbn = re.sub(r"[^0-9Xx]", "", isbn or "")
        if len(isbn) not in (10, 13):
            return []
        urls = [f"https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"]
        i10 = cls.isbn10(isbn)
        if i10:
            urls.append(f"https://images-na.ssl-images-amazon.com/images/P/{i10}.01.LZZZZZZZ.jpg")
        return urls

    def cover_from_isbn(self, book):
        """Try Open Library and Amazon cover images for the book's ISBN. True when one was saved."""
        if not (book.isbn and book.id and self.download_covers):
            return False
        for url in self.isbn_cover_urls(book.isbn):
            name = self.cache_cover(url, f"book_{book.id}")
            if name:
                book.cover_local = name
                book.cover_url = url.replace("?default=false", "")
                return True
        isbn = re.sub(r"[^0-9Xx]", "", book.isbn)
        for source in self.cover_sources:                     # e.g. Goodreads' ISBN page
            try:
                results = self._cached(source, "by_isbn", isbn)
            except MetadataProviderError:
                continue
            for meta in results:
                name = self.cache_cover(meta.cover_url, f"book_{book.id}")
                if name:
                    book.cover_local, book.cover_url = name, meta.cover_url
                    return True
        return False

    def apply(self, book, meta, overwrite=False):
        def fill(attr, value):
            if value and (overwrite or not getattr(book, attr)):
                setattr(book, attr, value)
        fill("isbn", meta.isbn)
        fill("publisher", meta.publisher)
        fill("description", meta.description)
        fill("page_count", meta.page_count)
        fill("year", meta.year)
        if not book.authors and meta.authors:
            book.authors = meta.authors_text
        if meta.cover_url:
            book.cover_url = meta.cover_url
            if self.download_covers and book.id:
                book.cover_local = self.cache_cover(meta.cover_url, f"book_{book.id}") or book.cover_local
        book.external_source = meta.source
        book.external_id = meta.external_id
        book.external_link = meta.link
        book.rebuild_search_text()

    def cache_cover(self, url, stem):
        """Download a cover once and keep it in static/covers (works offline afterwards)."""
        if not (self.cover_dir and self.http and self.enabled):
            return None
        if any(bad in (url or "") for bad in self.COVER_BLOCKLIST):
            return None
        try:
            data, ctype = self.http.get_bytes(url)
            if len(data) < 1200:      # Open Library returns a 1x1 gif when no cover exists
                return None
            ext = ".png" if "png" in ctype else ".jpg"
            os.makedirs(self.cover_dir, exist_ok=True)
            name = stem + ext
            with open(os.path.join(self.cover_dir, name), "wb") as fh:
                fh.write(data)
            return name
        except (MetadataProviderError, OSError) as exc:
            log.info("cover not cached (%s)", exc)
            return None
