"""Text normalisation helpers used by search and metadata matching (data normalisation)."""
import re
import unicodedata


def strip_accents(text):
    """'Tư duy nhanh và chậm' -> 'tu duy nhanh va cham'. Handles Vietnamese 'đ'."""
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def normalize_for_search(text):
    text = strip_accents(text or "").lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def tokens(text):
    return normalize_for_search(text).split()


def clean_title(title):
    """Remove noise before sending a title to an external API."""
    title = " ".join((title or "").split())
    title = re.sub(r"^(Sách|Book)\s+", "", title, flags=re.I)
    return title.strip(" -:")


def split_authors(raw):
    """'A, B & C' -> ['A', 'B', 'C']"""
    if not raw:
        return []
    parts = re.split(r",|&|;| and ", raw)
    return [" ".join(p.split()) for p in parts if p.strip()]


def similarity(a, b):
    """Jaccard similarity on normalised word tokens (0..1). Used to pick the best API match."""
    ta, tb = set(tokens(a)), set(tokens(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)
