"""Integration-boundary tests: API response normalisation, fallback, caching, error handling.
External APIs are replaced by FakeHttp so tests are fast and deterministic."""
from app.errors import MetadataProviderError
from app.models import Book
from app.services.metadata import OpenLibraryProvider, GoogleBooksProvider, MetadataService
from app.services.metadata.service import MetadataCache
from tests.conftest import FakeHttp

OL_SAMPLE = {"numFound": 1, "docs": [{
    "key": "/works/OL123W", "title": "Norwegian Wood", "author_name": ["Haruki Murakami"],
    "first_publish_year": 1987, "isbn": ["0375704027", "9780375704024"], "publisher": ["Vintage"],
    "number_of_pages_median": 296, "subject": ["Fiction", "Japan"], "language": ["eng"], "cover_i": 8231856}]}

GB_SAMPLE = {"items": [{"id": "abc", "volumeInfo": {
    "title": "Thinking, Fast and Slow", "authors": ["Daniel Kahneman"], "publishedDate": "2011-10-25",
    "description": "<p>A <b>great</b> book</p>", "pageCount": 499, "categories": ["Psychology"],
    "language": "en", "imageLinks": {"thumbnail": "http://books.google.com/books/content?id=abc&img=1&edge=curl"},
    "industryIdentifiers": [{"type": "ISBN_10", "identifier": "0374275637"}, {"type": "ISBN_13", "identifier": "978-0374275631"}],
    "infoLink": "http://books.google.com/books?id=abc"}}]}


def test_open_library_normalisation():
    meta = OpenLibraryProvider(FakeHttp({"openlibrary": OL_SAMPLE})).search("Norwegian Wood")[0]
    assert meta.title == "Norwegian Wood" and meta.authors == ["Haruki Murakami"]
    assert meta.isbn == "9780375704024"            # ISBN-13 preferred
    assert meta.page_count == 296 and meta.year == 1987 and meta.language == "English"
    assert meta.cover_url == "https://covers.openlibrary.org/b/id/8231856-L.jpg"
    assert meta.link == "https://openlibrary.org/works/OL123W"


def test_google_books_normalisation():
    meta = GoogleBooksProvider(FakeHttp({"googleapis": GB_SAMPLE})).search("Thinking Fast and Slow")[0]
    assert meta.isbn == "9780374275631"            # dashes removed
    assert meta.year == 2011
    assert meta.description == "A great book"      # HTML stripped
    assert meta.cover_url.startswith("https://") and "edge=curl" not in meta.cover_url


def test_malformed_payload_is_ignored():
    assert OpenLibraryProvider(FakeHttp({"openlibrary": {"docs": [{"no_title": 1}]}})).search("x") == []


def _service(providers):
    return MetadataService(providers, MetadataCache(), download_covers=False, enabled=True)


def test_fallback_to_second_provider(app):
    failing = OpenLibraryProvider(FakeHttp(error=MetadataProviderError("timeout")))
    google = GoogleBooksProvider(FakeHttp({"googleapis": GB_SAMPLE}))
    meta = _service([failing, google]).lookup("Thinking Fast and Slow", "Daniel Kahneman")
    assert meta.source == "googlebooks"


def test_all_providers_down_raises(app):
    down = MetadataProviderError("network")
    svc = _service([OpenLibraryProvider(FakeHttp(error=down)), GoogleBooksProvider(FakeHttp(error=down))])
    try:
        svc.lookup("Anything")
        assert False, "should raise"
    except MetadataProviderError:
        pass


def test_enrich_reports_error_without_crashing(app, user):
    down = MetadataProviderError("network")
    svc = _service([OpenLibraryProvider(FakeHttp(error=down))])
    book = Book(user_id=user.id, title="Rừng Na-uy", authors="Murakami Haruki")
    assert svc.enrich(book) == "error"
    assert book.cover_url is None


def test_not_found_when_no_good_match(app, user):
    svc = _service([OpenLibraryProvider(FakeHttp({"openlibrary": OL_SAMPLE}))])
    book = Book(user_id=user.id, title="Completely different title", authors="Nobody")
    assert svc.enrich(book) == "not_found"


def test_enrich_uses_english_hint_for_vietnamese_title(app, user):
    http = FakeHttp({"openlibrary": OL_SAMPLE})
    svc = _service([OpenLibraryProvider(http)])
    book = Book(user_id=user.id, title="Rừng Na-uy", authors="Murakami Haruki", search_hint="Norwegian Wood|Murakami")
    assert svc.enrich(book) == "ok"
    assert http.calls[0][1]["title"] == "Norwegian Wood"
    assert book.page_count == 296 and book.cover_url.endswith("-L.jpg") and book.external_source == "openlibrary"


def test_cache_prevents_second_http_call(app):
    http = FakeHttp({"openlibrary": OL_SAMPLE})
    svc = _service([OpenLibraryProvider(http)])
    svc.lookup("Norwegian Wood", "Murakami")
    n = len(http.calls)
    svc.lookup("Norwegian Wood", "Murakami")
    assert len(http.calls) == n


def test_circuit_breaker_skips_failed_provider(app):
    http = FakeHttp(error=MetadataProviderError("down"))
    svc = _service([OpenLibraryProvider(http)])
    for _ in range(3):
        try:
            svc.discover("economics")
        except MetadataProviderError:
            pass
    assert len(http.calls) == 1


def test_candidate_queries_extract_english_title():
    qs = MetadataService.candidate_queries("Tư duy nhanh và chậm (Thinking Fast and Slow)", "Daniel Kahneman")
    assert ("Thinking Fast and Slow", "Kahneman") in qs


def test_tiki_cleans_store_names_and_upsizes_images():
    from app.services.metadata.tiki import TikiProvider
    assert TikiProvider.clean_name("Sách - Số Đỏ - Vũ Trọng Phụng (Tái bản)") == "Số Đỏ"
    assert TikiProvider.clean_name("Hai Mặt Của Gia Đình") == "Hai Mặt Của Gia Đình"
    assert "/cache/750x750/" in TikiProvider.big_image("https://salt.tikicdn.com/cache/280x280/ts/product/a.jpg")
    parsed = TikiProvider(None)._parse({"data": [
        {"name": "Combo 3 cuốn sách", "thumbnail_url": "x", "primary_category_path": "1/2/8322/1"},
        {"name": "Sách Tôi Tự Học", "thumbnail_url": "https://salt.tikicdn.com/cache/280x280/a.jpg",
         "primary_category_path": "1/2/8322/316", "url_path": "toi-tu-hoc.html", "id": 7}]})
    assert [m.title for m in parsed] == ["Tôi Tự Học"] and parsed[0].link == "https://tiki.vn/toi-tu-hoc.html"


def test_isbn13_to_isbn10_for_amazon_covers():
    from app.services.metadata.service import MetadataService
    assert MetadataService.isbn10("978-0-06-231609-7") == "0062316095"
    assert MetadataService.isbn10("9791234567896") is None          # 979 prefix has no ISBN-10
    assert len(MetadataService.isbn_cover_urls("9780062316097")) == 2
