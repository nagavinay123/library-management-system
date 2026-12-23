"""API tests. They use in-memory SQLite, or the empty database in TEST_DATABASE_URL."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_session
from app.main import app, get_today

TEST_URL = os.getenv("TEST_DATABASE_URL")
START = date(2026, 1, 1)


@pytest.fixture
def client():
    if TEST_URL:
        engine = create_engine(TEST_URL)
    else:
        engine = create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
    Base.metadata.create_all(engine)
    Session = sessionmaker(engine, expire_on_commit=False)

    def session():
        with Session() as db:
            yield db

    app.dependency_overrides[get_session] = session
    set_day(0)
    # Not used as a context manager, so the app never touches the real database.
    yield TestClient(app)
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def set_day(days: int) -> None:
    app.dependency_overrides[get_today] = lambda: START + timedelta(days=days)


def add_book(client, number=1, copies=1) -> int:
    body = {
        "isbn": f"{9780000000000 + number}",
        "title": f"Book {number}",
        "author": "Author",
        "total_copies": copies,
    }
    response = client.post("/api/books", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def add_member(client, number=1, active=True) -> int:
    body = {
        "student_number": f"S{number}",
        "name": f"Student {number}",
        "email": f"s{number}@example.com",
        "active": active,
    }
    response = client.post("/api/members", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def borrow(client, book_id, member_id):
    return client.post("/api/loans", json={"book_id": book_id, "member_id": member_id})


def test_borrow_and_return_update_the_counts(client):
    book, member = add_book(client, copies=2), add_member(client)

    loan = borrow(client, book, member)
    assert loan.status_code == 201
    assert loan.json()["due_on"] == "2026-01-15"
    assert client.get(f"/api/books/{book}").json()["available_copies"] == 1
    assert client.get("/api/members").json()[0]["books_borrowed"] == 1

    returned = client.post(f"/api/loans/{loan.json()['id']}/return")
    assert returned.status_code == 200
    assert float(returned.json()["fine"]) == 0
    assert client.get(f"/api/books/{book}").json()["available_copies"] == 2
    assert client.get(f"/api/members/{member}").json()["books_borrowed"] == 0


def test_a_book_cannot_be_returned_twice(client):
    book = add_book(client)
    loan = borrow(client, book, add_member(client)).json()["id"]
    client.post(f"/api/loans/{loan}/return")

    assert client.post(f"/api/loans/{loan}/return").status_code == 409
    assert client.get(f"/api/books/{book}").json()["available_copies"] == 1


def test_late_return_is_fined_per_day_and_the_fine_is_then_fixed(client):
    loan = borrow(client, add_book(client), add_member(client)).json()["id"]

    set_day(14)  # the due date itself is not late
    assert client.get("/api/loans?status=overdue").json() == []
    set_day(17)
    assert client.get("/api/loans?status=overdue").json()[0]["id"] == loan
    assert client.get("/api/dashboard").json()["overdue"] == 1
    assert float(client.post(f"/api/loans/{loan}/return").json()["fine"]) == 1.50

    set_day(100)
    assert float(client.get("/api/loans?status=returned").json()[0]["fine"]) == 1.50


def test_borrowing_rules(client):
    member = add_member(client, 1)
    books = [add_book(client, n) for n in range(1, 5)]
    assert borrow(client, books[0], member).status_code == 201

    assert "already has" in borrow(client, books[0], member).json()["detail"]
    assert "No copies" in borrow(client, books[0], add_member(client, 2)).json()["detail"]
    assert "inactive" in borrow(client, books[1], add_member(client, 3, False)).json()["detail"]

    assert borrow(client, books[1], member).status_code == 201
    assert borrow(client, books[2], member).status_code == 201
    over_limit = borrow(client, books[3], member)
    assert over_limit.status_code == 409
    assert "limit of 3" in over_limit.json()["detail"]


def test_editing_copies_respects_loans(client):
    book = add_book(client, copies=2)
    borrow(client, book, add_member(client, 1))
    borrow(client, book, add_member(client, 2))
    body = {"isbn": "9780000000001", "title": "New title", "author": "Author"}

    assert client.put(f"/api/books/{book}", json=body | {"total_copies": 1}).status_code == 409
    updated = client.put(f"/api/books/{book}", json=body | {"total_copies": 5}).json()
    assert (updated["title"], updated["available_copies"]) == ("New title", 3)


def test_records_with_history_cannot_be_deleted(client):
    book, member = add_book(client, 1), add_member(client, 1)
    borrow(client, book, member)
    assert client.delete(f"/api/books/{book}").status_code == 409
    assert client.delete(f"/api/members/{member}").status_code == 409
    assert client.delete(f"/api/books/{add_book(client, 2)}").status_code == 204
    assert client.delete(f"/api/members/{add_member(client, 2)}").status_code == 204


def test_search_and_duplicates(client):
    add_book(client, 1)
    add_book(client, 2)
    assert [b["title"] for b in client.get("/api/books?search=book 2").json()] == ["Book 2"]
    assert client.get("/api/books?search=%25").json() == []  # "%" is not a wildcard

    duplicate = {"isbn": "978-0-000-00000-1", "title": "T", "author": "A", "total_copies": 1}
    assert client.post("/api/books", json=duplicate).status_code == 409


@pytest.mark.parametrize(
    "change", [{"isbn": "123"}, {"title": "  "}, {"total_copies": 0}, {"isbn": "٠" * 13}]
)
def test_invalid_books_are_rejected(client, change):
    body = {"isbn": "9780000000001", "title": "T", "author": "A", "total_copies": 1}
    assert client.post("/api/books", json=body | change).status_code == 422


def test_missing_records_return_404(client):
    assert client.get("/api/books/99").status_code == 404
    assert client.post("/api/loans/99/return").status_code == 404


@pytest.mark.skipif(not TEST_URL, reason="needs a database with row locks, such as MySQL")
def test_simultaneous_requests_cannot_lend_the_last_copy_twice(client):
    book = add_book(client, copies=1)
    members = [add_member(client, n) for n in range(8)]
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda m: borrow(client, book, m).status_code, members))
    assert sorted(codes) == [201] + [409] * 7
