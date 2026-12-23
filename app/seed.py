"""Add sample records to an empty database: python -m app.seed"""

from datetime import date, timedelta

from . import services
from .database import Base, SessionLocal, engine
from .schemas import BookIn, BorrowIn, MemberIn

BOOKS = [
    ("9780132350884", "Clean Code", "Robert C. Martin", "Programming", 3),
    ("9781492056355", "Fluent Python", "Luciano Ramalho", "Programming", 2),
    ("9780262033848", "Introduction to Algorithms", "Thomas H. Cormen", "Computer Science", 4),
    ("9780141439518", "Pride and Prejudice", "Jane Austen", "Fiction", 2),
    ("9780451524935", "1984", "George Orwell", "Fiction", 1),
]
MEMBERS = [
    ("S1001", "Asha Example", "asha@example.com"),
    ("S1002", "Ben Example", "ben@example.com"),
    ("S1003", "Chloe Example", "chloe@example.com"),
]


def main() -> None:
    Base.metadata.create_all(engine)
    today = date.today()
    with SessionLocal() as db:
        if services.list_books(db) or services.list_members(db):
            print("The database already has records, so nothing was added.")
            return
        books = [
            services.create_book(
                db, BookIn(isbn=i, title=t, author=a, category=c, total_copies=n)
            )
            for i, t, a, c, n in BOOKS
        ]
        members = [
            services.create_member(db, MemberIn(student_number=s, name=n, email=e))
            for s, n, e in MEMBERS
        ]
        # (book, member, days ago): the first loan is overdue
        for book, member, days_ago in [(0, 0, 20), (1, 0, 3), (4, 1, 1)]:
            services.borrow_book(
                db,
                BorrowIn(book_id=books[book].id, member_id=members[member].id),
                today - timedelta(days=days_ago),
            )
    print(f"Added {len(BOOKS)} books, {len(MEMBERS)} members and 3 loans.")


if __name__ == "__main__":
    main()
