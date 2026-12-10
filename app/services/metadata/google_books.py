"""Google Books REST API (https://developers.google.com/books/docs/v1/using).
Works without a key at low volume; set GOOGLE_BOOKS_API_KEY for higher quota."""
from .base import BookMetadata, MetadataProvider, Normalizer


class GoogleBooksProvider(MetadataProvider):
    name = "googlebooks"
    SEARCH_URL = "https://www.googleapis.com/books/v1/volumes"

    def __init__(self, http_client, api_key=""):
        super().__init__(http_client)
        self.api_key = api_key

    def _params(self, q, limit):
        p = {"q": q, "maxResults": min(limit, 40), "printType": "books"}
        if self.api_key:
            p["key"] = self.api_key
        return p

    def search(self, title, author=None, limit=5):
        q = f'intitle:"{title}"' + (f' inauthor:"{author}"' if author else "")
        return self._parse(self.http.get_json(self.SEARCH_URL, self._params(q, limit)))

    def search_free_text(self, query, limit=12):
        return self._parse(self.http.get_json(self.SEARCH_URL, self._params(query, limit)))

    def _parse(self, data):
        results = []
        for item in (data or {}).get("items", []):
            info = item.get("volumeInfo", {})
            if not info.get("title"):
                continue
            title = info["title"] + (f": {info['subtitle']}" if info.get("subtitle") else "")
            images = info.get("imageLinks", {})
            cover = images.get("thumbnail") or images.get("smallThumbnail")
            if cover:
                cover = Normalizer.https(cover).replace("&edge=curl", "")
            ids = [i.get("identifier") for i in info.get("industryIdentifiers", [])]
            results.append(BookMetadata(
                title=title,
                authors=info.get("authors", [])[:4],
                year=Normalizer.year(info.get("publishedDate")),
                isbn=Normalizer.isbn(ids),
                publisher=info.get("publisher"),
                description=Normalizer.text(info.get("description"), 1500),
                page_count=Normalizer.positive_int(info.get("pageCount")),
                categories=info.get("categories", [])[:6],
                language=Normalizer.language(info.get("language")),
                cover_url=cover,
                source=self.name,
                external_id=item.get("id"),
                link=Normalizer.https(info.get("infoLink")),
                average_rating=info.get("averageRating"),
            ))
        return results
