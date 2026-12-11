"""A tiny HTTP client wrapper: timeouts, retries with back-off, and translation of every
low-level failure into a MetadataProviderError (error handling at the integration boundary)."""
import time

import requests

from app.errors import MetadataProviderError


class HttpClient:
    def __init__(self, timeout=8, max_retries=2, backoff=0.5, session=None):
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": "ReadingTracker/1.0 (student project)"})

    def get_json(self, url, params=None):
        last_error = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout)
                if resp.status_code == 429 or resp.status_code >= 500:
                    # rate limited / server error -> retry
                    last_error = MetadataProviderError(f"{url} answered HTTP {resp.status_code}")
                elif resp.status_code >= 400:
                    raise MetadataProviderError(f"{url} answered HTTP {resp.status_code}")
                else:
                    try:
                        return resp.json()
                    except ValueError:
                        raise MetadataProviderError(f"{url} returned invalid JSON")
            except requests.Timeout:
                last_error = MetadataProviderError(f"Timeout after {self.timeout}s calling {url}")
            except requests.ConnectionError as exc:
                last_error = MetadataProviderError(f"Network error calling {url}: {exc.__class__.__name__}")
            if attempt < self.max_retries:
                time.sleep(self.backoff * (2 ** attempt))
        raise last_error

    BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

    def get_text(self, url, params=None):
        """Fetch an HTML page (used for cover look-ups on sites without a JSON API)."""
        try:
            resp = self.session.get(url, params=params, timeout=self.timeout,
                                    headers={"User-Agent": self.BROWSER_UA, "Accept-Language": "en"})
        except requests.RequestException as exc:
            raise MetadataProviderError(f"Network error calling {url}: {exc.__class__.__name__}")
        if resp.status_code != 200:
            raise MetadataProviderError(f"{url} answered HTTP {resp.status_code}")
        return resp.text

    def get_bytes(self, url, max_bytes=3_000_000):
        try:
            resp = self.session.get(url, timeout=self.timeout, stream=True)
            if resp.status_code != 200:
                raise MetadataProviderError(f"Image HTTP {resp.status_code}")
            data = resp.raw.read(max_bytes + 1, decode_content=True)
            if len(data) > max_bytes:
                raise MetadataProviderError("Image too large")
            return data, resp.headers.get("Content-Type", "")
        except requests.RequestException as exc:
            raise MetadataProviderError(f"Image download failed: {exc.__class__.__name__}")
