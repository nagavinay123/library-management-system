"""Shapes of the API's requests and responses."""

from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator


def text(max_length: int, min_length: int = 1):
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length),
    ]


class BookIn(BaseModel):
    isbn: str
    title: text(255)
    author: text(255)
    category: text(100, min_length=0) = ""
    total_copies: int = Field(ge=1, le=10_000)

    @field_validator("isbn")
    @classmethod
    def clean_isbn(cls, value: str) -> str:
        isbn = value.replace("-", "").replace(" ", "").upper()
        body = isbn[:-1] if len(isbn) == 10 and isbn.endswith("X") else isbn
        if len(isbn) not in (10, 13) or not (body.isascii() and body.isdigit()):
            raise ValueError("ISBN must have 10 or 13 digits")
        return isbn


class BookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    isbn: str
    title: str
    author: str
    category: str
    total_copies: int
    available_copies: int


class MemberIn(BaseModel):
    student_number: text(30)
    name: text(255)
    email: EmailStr = Field(max_length=255)
    active: bool = True


class MemberOut(BaseModel):
    id: int
    student_number: str
    name: str
    email: str
    active: bool
    books_borrowed: int


class BorrowIn(BaseModel):
    book_id: int
    member_id: int


class LoanOut(BaseModel):
    id: int
    book_id: int
    book_title: str
    member_id: int
    member_name: str
    borrowed_on: date
    due_on: date
    returned_on: date | None
    overdue: bool
    fine: Decimal


class DashboardOut(BaseModel):
    titles: int
    copies: int
    members: int
    on_loan: int
    overdue: int
