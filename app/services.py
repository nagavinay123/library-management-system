"""Library rules. The web layer in main.py only calls these functions."""

from datetime import date, timedelta
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .config import settings
from .models import Book, Loan, Member
from .schemas import BookIn, BorrowIn, DashboardOut, LoanOut, MemberIn, MemberOut

LoanStatus = Literal["all", "active", "overdue", "returned"]


class NotFound(Exception):
    """The record does not exist (HTTP 404)."""


class RuleBroken(Exception):
    """The request is valid but breaks a library rule (HTTP 409)."""


def _get(session: Session, model, record_id: int, lock: bool = False):
    # Locking the row makes simultaneous borrow/return requests wait for each other in MySQL.
    record = session.get(model, record_id, with_for_update=lock)
    if record is None:
        raise NotFound(f"{model.__name__} {record_id} was not found")
    return record


def _commit(session: Session, duplicate_message: str) -> None:
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise RuleBroken(duplicate_message) from error


# ---------- Books ----------

DUPLICATE_BOOK = "A book with this ISBN already exists"


def list_books(session: Session, search: str = "") -> list[Book]:
    query = select(Book).order_by(Book.title)
    if search:
        query = query.where(
            or_(
                Book.title.icontains(search, autoescape=True),
                Book.author.icontains(search, autoescape=True),
                Book.category.icontains(search, autoescape=True),
                Book.isbn.contains(search.replace("-", ""), autoescape=True),
            )
        )
    return list(session.scalars(query))


def get_book(session: Session, book_id: int) -> Book:
    return _get(session, Book, book_id)


def create_book(session: Session, data: BookIn) -> Book:
    book = Book(**data.model_dump(), available_copies=data.total_copies)
    session.add(book)
    _commit(session, DUPLICATE_BOOK)
    return book


def update_book(session: Session, book_id: int, data: BookIn) -> Book:
    book = _get(session, Book, book_id, lock=True)
    on_loan = book.total_copies - book.available_copies
    if data.total_copies < on_loan:
        raise RuleBroken(f"Total copies cannot be less than the {on_loan} currently on loan")
    for field, value in data.model_dump().items():
        setattr(book, field, value)
    book.available_copies = data.total_copies - on_loan
    _commit(session, DUPLICATE_BOOK)
    return book


def delete_book(session: Session, book_id: int) -> None:
    book = _get(session, Book, book_id, lock=True)
    if session.scalar(select(Loan.id).where(Loan.book_id == book_id).limit(1)):
        raise RuleBroken("This book has loan history, so it cannot be deleted")
    session.delete(book)
    session.commit()


# ---------- Members ----------

DUPLICATE_MEMBER = "A member with this student number or email already exists"


def _open_loans(session: Session, member_id: int) -> int:
    return session.scalar(
        select(func.count(Loan.id)).where(Loan.member_id == member_id, Loan.returned_on.is_(None))
    )


def _member_out(member: Member, books_borrowed: int) -> MemberOut:
    return MemberOut(
        id=member.id,
        student_number=member.student_number,
        name=member.name,
        email=member.email,
        active=member.active,
        books_borrowed=books_borrowed,
    )


def list_members(session: Session, search: str = "") -> list[MemberOut]:
    borrowed = func.count(Loan.id)
    query = (
        select(Member, borrowed)
        .outerjoin(Loan, (Loan.member_id == Member.id) & Loan.returned_on.is_(None))
        .group_by(Member.id)
        .order_by(Member.name)
    )
    if search:
        query = query.where(
            or_(
                Member.name.icontains(search, autoescape=True),
                Member.student_number.icontains(search, autoescape=True),
                Member.email.icontains(search, autoescape=True),
            )
        )
    return [_member_out(member, count) for member, count in session.execute(query)]


def get_member(session: Session, member_id: int) -> MemberOut:
    return _member_out(_get(session, Member, member_id), _open_loans(session, member_id))


def create_member(session: Session, data: MemberIn) -> MemberOut:
    member = Member(**data.model_dump())
    session.add(member)
    _commit(session, DUPLICATE_MEMBER)
    return _member_out(member, 0)


def update_member(session: Session, member_id: int, data: MemberIn) -> MemberOut:
    member = _get(session, Member, member_id, lock=True)
    for field, value in data.model_dump().items():
        setattr(member, field, value)
    _commit(session, DUPLICATE_MEMBER)
    return _member_out(member, _open_loans(session, member_id))


def delete_member(session: Session, member_id: int) -> None:
    member = _get(session, Member, member_id, lock=True)
    if session.scalar(select(Loan.id).where(Loan.member_id == member_id).limit(1)):
        raise RuleBroken("This member has loan history. Mark them inactive instead")
    session.delete(member)
    session.commit()


# ---------- Loans ----------


def _loan_out(loan: Loan, today: date) -> LoanOut:
    return LoanOut(
        id=loan.id,
        book_id=loan.book_id,
        book_title=loan.book.title,
        member_id=loan.member_id,
        member_name=loan.member.name,
        borrowed_on=loan.borrowed_on,
        due_on=loan.due_on,
        returned_on=loan.returned_on,
        overdue=loan.is_overdue(today),
        fine=loan.fine_as_of(today, settings.fine_per_day),
    )


def list_loans(
    session: Session, today: date, status: LoanStatus = "all", member_id: int | None = None
) -> list[LoanOut]:
    query = (
        select(Loan)
        .options(joinedload(Loan.book), joinedload(Loan.member))
        .order_by(Loan.borrowed_on.desc(), Loan.id.desc())
    )
    if status == "returned":
        query = query.where(Loan.returned_on.is_not(None))
    elif status != "all":
        query = query.where(Loan.returned_on.is_(None))
    if status == "overdue":
        query = query.where(Loan.due_on < today)
    if member_id is not None:
        query = query.where(Loan.member_id == member_id)
    return [_loan_out(loan, today) for loan in session.scalars(query)]


def borrow_book(session: Session, data: BorrowIn, today: date) -> LoanOut:
    # Always lock the member before the book, so two requests cannot deadlock.
    member = _get(session, Member, data.member_id, lock=True)
    book = _get(session, Book, data.book_id, lock=True)

    if not member.active:
        raise RuleBroken(f"{member.name}'s membership is inactive")
    open_book_ids = session.scalars(
        select(Loan.book_id).where(Loan.member_id == member.id, Loan.returned_on.is_(None))
    ).all()
    if book.id in open_book_ids:
        raise RuleBroken(f"{member.name} already has this book")
    if len(open_book_ids) >= settings.max_books_per_member:
        raise RuleBroken(
            f"{member.name} has reached the limit of {settings.max_books_per_member} books"
        )
    if book.available_copies == 0:
        raise RuleBroken(f"No copies of “{book.title}” are available")

    book.available_copies -= 1
    loan = Loan(
        book=book,
        member=member,
        borrowed_on=today,
        due_on=today + timedelta(days=settings.loan_days),
    )
    session.add(loan)
    session.commit()
    return _loan_out(loan, today)


def return_book(session: Session, loan_id: int, today: date) -> LoanOut:
    loan = _get(session, Loan, loan_id, lock=True)
    if loan.returned_on is not None:
        raise RuleBroken(f"This book was already returned on {loan.returned_on}")
    book = _get(session, Book, loan.book_id, lock=True)

    loan.fine = loan.fine_as_of(today, settings.fine_per_day)
    loan.returned_on = today
    book.available_copies += 1
    session.commit()
    return _loan_out(loan, today)


# ---------- Dashboard ----------


def dashboard(session: Session, today: date) -> DashboardOut:
    titles, copies = session.execute(
        select(func.count(Book.id), func.coalesce(func.sum(Book.total_copies), 0))
    ).one()
    open_loans = select(func.count(Loan.id)).where(Loan.returned_on.is_(None))
    return DashboardOut(
        titles=titles,
        copies=copies,
        members=session.scalar(select(func.count(Member.id))),
        on_loan=session.scalar(open_loans),
        overdue=session.scalar(open_loans.where(Loan.due_on < today)),
    )
