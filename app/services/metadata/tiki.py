"""Tiki.vn product search - a Vietnamese bookstore whose public JSON search is the best source
of covers for Vietnamese editions (Open Library / Google Books rarely have them).
Only title, cover and a link are used; no key needed."""
import re

from .base import BookMetadata, MetadataProvider

_PREFIX = re.compile(r"^\s*(?:\[[^\]]*\]\s*)?(?:sách|sach|book)\s*[-:–|]?\s*", re.I)
_BUNDLE = re.compile(r"^\s*(?:combo|bộ\s*\d|set\s)", re.I)
_SPLIT = re.compile(r"\s+[-–|]\s+|\s*\(|\s*\[")


class TikiProvider(MetadataProvider):
    name = "tiki"
    use_for_matching = False          # store listings have no author: only trusted for covers / browsing
    SEARCH_URL = "https://tiki.vn/api/v2/products"
    BOOK_CATEGORY = "/8322/"          # "Nhà sách Tiki" in primary_category_path

    def search(self, title, author=None, limit=5):
        return self.search_free_text(f"{title} {author or ''}".strip(), limit)

    def search_free_text(self, query, limit=12):
        data = self.http.get_json(self.SEARCH_URL, {"q": query, "limit": max(limit, 10)})
        return self._parse(data)[:limit]

    @staticmethod
    def clean_name(name):
        """'Sách - Số Đỏ - Vũ Trọng Phụng (Tái bản)' -> 'Số Đỏ'"""
        name = _PREFIX.sub("", name or "")
        return _SPLIT.split(name)[0].strip(" -:") or name.strip()

    @staticmethod
    def big_image(url):
        # thumbnails look like .../cache/280x280/ts/product/...; ask the CDN for a larger rendition
        return re.sub(r"/cache/\d+x\d+/", "/cache/750x750/", url) if url else url

    def _parse(self, data):
        results = []
        for item in (data or {}).get("data", []):
            name = item.get("name") or ""
            if not name or _BUNDLE.match(name):
                continue
            if self.BOOK_CATEGORY not in (item.get("primary_category_path") or "/8322/"):
                continue
            results.append(BookMetadata(
                title=self.clean_name(name),
                authors=[item["author_name"]] if item.get("author_name") else [],
                cover_url=self.big_image(item.get("thumbnail_url")),
                language="Vietnamese",
                source=self.name,
                external_id=str(item.get("id") or ""),
                link=f"https://tiki.vn/{item['url_path']}" if item.get("url_path") else None,
            ))
        return results
