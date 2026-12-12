"""System tests through the HTTP interface (web pages + REST API)."""


def test_login_required(app):
    r = app.test_client().get("/home")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_login_with_phone_and_wrong_password(app, user):
    c = app.test_client()
    assert b"Incorrect" in c.post("/login", data={"identifier": "0901234567", "password": "nope"}).data
    r = c.post("/login", data={"identifier": "0901234567", "password": "Password1"})
    assert r.status_code == 302


def test_pages_render(client):
    for url in ["/home", "/library", "/stats", "/lending", "/settings", "/discover", "/import"]:
        assert client.get(url).status_code == 200, url
    assert "/discover" in client.get("/books/new").headers["Location"]     # adding lives on Discover now


def test_rest_crud(client):
    r = client.post("/api/books", json={"title": "Atomic Habits", "authors": "James Clear", "page_count": 320})
    assert r.status_code == 201
    book_id = r.get_json()["id"]
    assert client.get(f"/api/books?q=atomic").get_json()["count"] == 1
    r = client.put(f"/api/books/{book_id}", json={"status": "reading", "current_page": 50})
    assert r.get_json()["progress_percent"] == 16
    r = client.post(f"/api/books/{book_id}/progress", json={"current_page": 320})
    assert r.get_json()["book"]["status"] == "finished"
    assert client.put(f"/api/books/{book_id}", json={"rating": 9}).status_code == 422
    assert client.delete(f"/api/books/{book_id}").status_code == 204
    assert client.get(f"/api/books/{book_id}").status_code == 404


def test_api_rejects_non_json(client):
    assert client.post("/api/books", data="hello").status_code == 422


def test_web_crud_flow(client):
    r = client.post("/books/new", data={"title": "Sapiens", "authors": "Yuval Noah Harari"})
    assert r.status_code == 302
    book_id = int(r.headers["Location"].rstrip("/").split("/")[-1])
    assert b"Sapiens" in client.get(f"/books/{book_id}").data
    client.post(f"/books/{book_id}/edit", data={"title": "Sapiens: A Brief History", "authors": "Harari", "status": "want_to_read"})
    assert b"A Brief History" in client.get("/library?q=brief").data
    client.post(f"/books/{book_id}/delete")
    assert client.get(f"/books/{book_id}").status_code == 302  # NotFound -> flash + redirect


def test_one_search_box_shows_library_matches_and_footer(client):
    client.post("/api/books", json={"title": "Atomic Habits", "authors": "James Clear"})
    html = client.get("/discover?q=atomic").get_data(as_text=True)
    assert "In your library" in html and "Atomic Habits" in html
    assert "Contact us" in html and "hello@gardenofwords.com" in html


def test_export_csv(client):
    client.post("/api/books", json={"title": "Sapiens", "authors": "Harari"})
    r = client.get("/export")
    assert r.mimetype == "text/csv" and "Sapiens" in r.get_data(as_text=True)


def test_add_from_discover_returns_to_search(client):
    r = client.post("/books/new", data={"title": "Dune", "authors": "Frank Herbert", "status": "reading",
                                        "current_page": "10", "next": "/discover?q=dune"})
    assert r.headers["Location"].endswith("/discover?q=dune")
    assert "Dune" in client.get("/library").get_data(as_text=True)


def test_settings_changes_name_but_never_email_or_phone(client, user):
    before = (user.email, user.phone)
    client.post("/settings", data={"action": "account", "full_name": "New Name",
                                   "email": "other@x.com", "phone": "0999999999"})
    assert (user.full_name, user.email, user.phone) == ("New Name",) + before
