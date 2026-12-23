"""Database tables: books, members and loans."""

from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Book(Base):
    __tablename__ = "books"
    __table_args__ = (
        CheckConstraint(
            "available_copies >= 0 AND available_copies <= total_copies", name="ck_books_copies"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    isbn: Mapped[str] = mapped_column(String(13), unique=True)
    title: Mapped[str] = mapped_column(String(255), index=True)
    author: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(100), default="")
    total_copies: Mapped[int]
    available_copies: Mapped[int]


class Member(Base):
    """A library user, normally a student."""

    __tablename__ = "members"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_number: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    active: Mapped[bool] = mapped_column(default=True)


class Loan(Base):
    """One copy of a book borrowed by one member. Kept after return as history."""

    __tablename__ = "loans"

    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"), index=True)
    borrowed_on: Mapped[date]
    due_on: Mapped[date]
    returned_on: Mapped[date | None]
    # Final fine, fixed when the book is returned.
    fine: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))

    book: Mapped[Book] = relationship()
    member: Mapped[Member] = relationship()

    def is_overdue(self, today: date) -> bool:
        return self.returned_on is None and today > self.due_on

    def fine_as_of(self, today: date, per_day: Decimal) -> Decimal:
        """The fixed fine for a returned loan, or the amount accrued so far for an open one."""
        if self.returned_on is not None:
            return self.fine or Decimal(0)
        return per_day * max(0, (today - self.due_on).days)
