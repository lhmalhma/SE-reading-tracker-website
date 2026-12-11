"""Goodreads as a *cover-only* source (no public API any more): its ISBN redirect and its search
page both carry cover images, which fills the gaps Open Library / Google Books / Tiki leave.
Used only as the last fallback in MetadataService, one request per missing cover, cached."""
import html
import re

from .base import BookMetadata

_NO_PHOTO = "nophoto"
_SIZE = re.compile(r"\._[A-Z]{2}\d+_\.")          # ..._SY75_.jpg -> full-size image


class GoodreadsCovers:
    name = "goodreads"
    SEARCH_URL = "https://www.goodreads.com/search"
    ISBN_URL = "https://www.goodreads.com/book/isbn/{isbn}"

    def __init__(self, http_client):
        self.http = http_client

    @staticmethod
    def _full(url):
        return _SIZE.sub(".", html.unescape(url or ""))

    def search_free_text(self, query, limit=5):
        page = self.http.get_text(self.SEARCH_URL, {"q": query})
        results = []
        for row in page.split("<tr itemscope")[1:limit + 1]:
            img = re.search(r'class="bookCover"[^>]*src="([^"]+)"', row)
            title = re.search(r'class="bookTitle".*?<span[^>]*>(.*?)</span>', row, re.S)
            authors = re.findall(r'class="authorName".*?<span itemprop="name">(.*?)</span>', row, re.S)
            link = re.search(r'class="bookTitle"[^>]*href="([^"]+)"', row)
            if not (img and title) or _NO_PHOTO in img.group(1):
                continue
            results.append(BookMetadata(
                title=html.unescape(re.sub(r"\s+", " ", title.group(1))).strip(),
                authors=[html.unescape(a).strip() for a in authors][:3],
                cover_url=self._full(img.group(1)), source=self.name,
                link="https://www.goodreads.com" + link.group(1).split("?")[0] if link else None))
        return results

    def by_isbn(self, isbn):
        page = self.http.get_text(self.ISBN_URL.format(isbn=isbn))
        m = re.search(r'property="og:image" content="([^"]+)"', page)
        title = re.search(r'property="og:title" content="([^"]+)"', page)
        if not m or "gr-assets.com/assets" in m.group(1) or _NO_PHOTO in m.group(1):
            return []
        return [BookMetadata(title=html.unescape(title.group(1)) if title else "", cover_url=m.group(1),
                             source=self.name)]
