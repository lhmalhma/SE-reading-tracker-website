"""Open Library REST API (https://openlibrary.org/dev/docs/api/search) - free, no key."""
from .base import BookMetadata, MetadataProvider, Normalizer


class OpenLibraryProvider(MetadataProvider):
    name = "openlibrary"
    SEARCH_URL = "https://openlibrary.org/search.json"
    COVER_URL = "https://covers.openlibrary.org/b/id/{cover_id}-L.jpg"
    FIELDS = ("key,title,author_name,first_publish_year,isbn,publisher,number_of_pages_median,"
              "subject,language,cover_i,ratings_average,first_sentence")

    def search(self, title, author=None, limit=5):
        params = {"title": title, "limit": limit, "fields": self.FIELDS}
        if author:
            params["author"] = author
        return self._parse(self.http.get_json(self.SEARCH_URL, params))

    def search_free_text(self, query, limit=12):
        params = {"q": query, "limit": limit, "fields": self.FIELDS}
        return self._parse(self.http.get_json(self.SEARCH_URL, params))

    def search_subject(self, subject, limit=12):
        params = {"subject": subject, "limit": limit, "fields": self.FIELDS, "sort": "rating"}
        return self._parse(self.http.get_json(self.SEARCH_URL, params))

    def _parse(self, data):
        results = []
        for doc in (data or {}).get("docs", []):
            if not doc.get("title"):
                continue
            cover_id = doc.get("cover_i")
            key = doc.get("key")
            results.append(BookMetadata(
                title=doc["title"],
                authors=doc.get("author_name", [])[:4],
                year=Normalizer.year(doc.get("first_publish_year")),
                isbn=Normalizer.isbn(doc.get("isbn", [])[:20]),
                publisher=(doc.get("publisher") or [None])[0],
                description=Normalizer.text((doc.get("first_sentence") or [None])[0], 1000),
                page_count=Normalizer.positive_int(doc.get("number_of_pages_median")),
                categories=(doc.get("subject") or [])[:6],
                language=Normalizer.language((doc.get("language") or [None])[0]),
                cover_url=self.COVER_URL.format(cover_id=cover_id) if cover_id else None,
                source=self.name,
                external_id=key,
                link=f"https://openlibrary.org{key}" if key else None,
                average_rating=doc.get("ratings_average"),
            ))
        return results
