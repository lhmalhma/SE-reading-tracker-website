"""Component tests for LibraryService (CRUD, search, status, progress, lending) + CSV import + auth."""
import pytest

from app.errors import ValidationError, NotFoundError, InvalidTransitionError, AuthError
from app.services.library_service import LibraryService
from app.services.csv_importer import CsvBookImporter
from app.services.auth_service import AuthService
from app.services.statistics import ReadingStatistics


def test_add_and_get(user):
    lib = LibraryService(user)
    b = lib.add({"title": "  Tư duy   nhanh và chậm ", "authors": "Daniel Kahneman", "page_count": "499"})
    assert b.title == "Tư duy nhanh và chậm" and b.page_count == 499 and b.status == "want_to_read"
    assert lib.get(b.id).id == b.id


@pytest.mark.parametrize("data,msg", [({"title": ""}, "Title"), ({"title": "x", "rating": "7"}, "Rating"),
                                      ({"title": "x", "page_count": "abc"}, "whole number"),
                                      ({"title": "x", "cover_url": "javascript:alert(1)"}, "Cover URL")])
def test_add_validation(user, data, msg):
    with pytest.raises(ValidationError, match=msg):
        LibraryService(user).add(data)


def test_duplicate_rejected(user):
    lib = LibraryService(user)
    lib.add({"title": "Norwegian Wood", "authors": "Murakami"})
    with pytest.raises(ValidationError):
        lib.add({"title": "norwegian  wood", "authors": "Murakami"})


def test_search_is_accent_insensitive_and_multi_word(user):
    lib = LibraryService(user)
    lib.add({"title": "Tư duy nhanh và chậm", "authors": "Daniel Kahneman", "category": "Psychology"})
    lib.add({"title": "Rừng Na-uy", "authors": "Murakami Haruki", "category": "Literature"})
    assert [b.title for b in lib.search("tu duy")] == ["Tư duy nhanh và chậm"]
    assert [b.title for b in lib.search("murakami rung")] == ["Rừng Na-uy"]
    assert len(lib.search(category="Psychology")) == 1
    assert lib.search("nothing-matches") == []


def test_update_and_invalid_transition(user):
    lib = LibraryService(user)
    b = lib.add({"title": "Book", "page_count": 100, "status": "finished"})
    assert b.finished_at is not None and b.current_page == 100
    with pytest.raises(InvalidTransitionError):
        lib.change_status(b.id, "abandoned")
    lib.change_status(b.id, "reading")
    assert lib.get(b.id).finished_at is None


def test_log_progress_moves_status_automatically(user):
    lib = LibraryService(user)
    b = lib.add({"title": "Short book", "page_count": 50})
    b, pages = lib.log_progress(b.id, 20, minutes=30)
    assert pages == 20 and b.status == "reading" and b.progress_percent == 40
    b, pages = lib.log_progress(b.id, 50)
    assert b.status == "finished" and pages == 30
    with pytest.raises(ValidationError):
        lib.log_progress(b.id, 60)


def test_delete_and_not_found(user):
    lib = LibraryService(user)
    b = lib.add({"title": "Temp"})
    lib.delete(b.id)
    with pytest.raises(NotFoundError):
        lib.get(b.id)


def test_users_cannot_see_each_others_books(user, other_user):
    b = LibraryService(user).add({"title": "Private book"})
    with pytest.raises(NotFoundError):
        LibraryService(other_user).get(b.id)
    assert LibraryService(other_user).search("private") == []


def test_lend_and_return(user):
    lib = LibraryService(user)
    b = lib.add({"title": "Lend me"})
    lib.lend(b.id, "Phương", "p@x.com")
    with pytest.raises(ValidationError):
        lib.lend(b.id, "Someone else")
    assert len(lib.active_loans()) == 1
    lib.return_book(b.id)
    assert lib.active_loans() == []


def test_csv_import_cp1258_with_empty_rows_and_repair(user):
    header = "Lĩnh vực 1,Lĩnh vực 2,Tên sách,Tên tác giả/Tên tạp chí,Năm XB,Ngôn ngữ,Từ khóa liên quan,Người mượn,Ngày mượn,Email người mượn\r\n"
    rows = ("Literature,,R?ng Na-uy ,Murakami Haruki,,Ti?ng Vi?t,,,,\r\n"
            ",,,,,,,,,\r\n"
            "History,,Vietnam: An Epic Tragedy,Max Hastings,2018,English,,Ma T. Q. Trang,10/7/2026,t@x.com\r\n")
    raw = (header + rows).encode("cp1258", errors="replace")
    res = CsvBookImporter(user).import_bytes(raw)
    assert res.created == 2 and res.skipped_empty == 1 and res.loans == 1
    titles = {b.title for b in user.books}
    assert "Rừng Na-uy" in titles                       # damaged text repaired
    assert {b.language for b in user.books} == {"Vietnamese", "English"}
    loan = [b for b in user.books if b.loans][0].loans[0]
    assert loan.lent_on.month == 10 and loan.lent_on.day == 7


def test_auth_register_login_reset(app):
    AuthService.register("Lan", "lan@x.com", "Secret123", "0912345678")
    assert AuthService.authenticate("+84 912 345 678", "Secret123").email == "lan@x.com"   # phone login, +84 normalised
    for bad_phone in ("", "091234567", "09123456789", "09123abc78", "+84912345678", "0912 345 678"):
        with pytest.raises(ValidationError):                                         # required, exactly 10 digits
            AuthService.register("X", "x@x.com", "Secret123", bad_phone)
    with pytest.raises(ValidationError):
        AuthService.register("Dup", "dup@x.com", "Secret123", "0912345678")          # one phone = one account
    with pytest.raises(AuthError):
        AuthService.authenticate("lan@x.com", "wrong")
    with pytest.raises(ValidationError):
        AuthService.register("Lan", "lan@x.com", "Secret123", "0999999999")         # duplicate email
    with pytest.raises(ValidationError):
        AuthService.register("Bad", "bad@x.com", "short", "0999999998")             # weak password
    user, token = AuthService.create_reset_token("0912345678")                       # phone -> account email
    assert user.email == "lan@x.com"
    AuthService.reset_password(token, "NewPass456")
    assert AuthService.authenticate("lan@x.com", "NewPass456")
    with pytest.raises(AuthError):
        AuthService.reset_password(token, "Another789")                             # token single-use


def test_statistics(user):
    from datetime import date, timedelta
    lib = LibraryService(user)
    a = lib.add({"title": "A", "page_count": 100, "category": "Psychology"})
    today = date.today()
    lib.log_progress(a.id, 30, day=today - timedelta(days=1))
    lib.log_progress(a.id, 100, day=today)
    lib.rate(a.id, 5)
    s = ReadingStatistics(user)
    assert s.status_counts()["finished"] == 1
    assert s.pages_read_total() == 100
    assert s.streaks()["current"] == 2
    assert s.average_rating() == 5
    assert s.reader_profile()["top_category"] == "Psychology"


def test_update_contact_keeps_email_and_phone_unique(app):
    a = AuthService.register("A", "a@x.com", "Secret123", "0911111111")
    AuthService.register("B", "b@x.com", "Secret123", "0922222222")
    with pytest.raises(ValidationError):
        AuthService.update_contact(a, "b@x.com", "0911111111")
    with pytest.raises(ValidationError):
        AuthService.update_contact(a, "a@x.com", "0922222222")
    AuthService.update_contact(a, "New@X.com", "0933333333")
    assert (a.email, a.phone) == ("new@x.com", "0933333333")
