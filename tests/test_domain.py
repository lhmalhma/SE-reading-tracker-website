"""Unit tests - domain layer (text normalisation + reading-status state machine)."""
import pytest

from app.domain.text import strip_accents, normalize_for_search, similarity, split_authors, clean_title
from app.domain.reading_status import ReadingStateMachine, ReadingStatus
from app.errors import InvalidTransitionError


def test_strip_accents_vietnamese():
    assert strip_accents("Tư duy nhanh và chậm") == "Tu duy nhanh va cham"
    assert strip_accents("Đỉnh cao đế quốc") == "Dinh cao de quoc"


def test_normalize_for_search_removes_punctuation_and_case():
    assert normalize_for_search("  Debt: The First 5,000 Years!! ") == "debt the first 5 000 years"


def test_split_authors():
    assert split_authors("Carol Tavris, Elliot Aronson") == ["Carol Tavris", "Elliot Aronson"]
    assert split_authors("Gillian Butler & Freda McManus") == ["Gillian Butler", "Freda McManus"]
    assert split_authors("") == []


def test_clean_title_removes_prefix():
    assert clean_title("Sách Cuộc Đời Của Nấm") == "Cuộc Đời Của Nấm"


@pytest.mark.parametrize("a,b,expected_min", [("Norwegian Wood", "Norwegian wood", 1.0), ("Debt", "Debt the first 5000 years", 0.2)])
def test_similarity(a, b, expected_min):
    assert similarity(a, b) >= expected_min


def test_similarity_unrelated_is_zero():
    assert similarity("Atomic Habits", "Norwegian Wood") == 0


# ---- state machine (equivalence partitions: valid / invalid transitions) ----
@pytest.mark.parametrize("cur,new", [("want_to_read", "reading"), ("reading", "finished"),
                                     ("finished", "reading"), ("abandoned", "reading"), ("reading", "reading")])
def test_valid_transitions(cur, new):
    assert ReadingStateMachine.change(cur, new) == ReadingStatus(new)


@pytest.mark.parametrize("cur,new", [("finished", "abandoned"), ("abandoned", "finished")])
def test_invalid_transitions(cur, new):
    with pytest.raises(InvalidTransitionError):
        ReadingStateMachine.change(cur, new)


def test_unknown_status():
    with pytest.raises(InvalidTransitionError):
        ReadingStatus.parse("sleeping")
