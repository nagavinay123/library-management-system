"""Web layer: REST API under /api and the web page at /."""

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from . import services
from .database import Base, engine, get_session
from .schemas import BookIn, BookOut, BorrowIn, DashboardOut, LoanOut, MemberIn, MemberOut


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Library Management System", version="1.0.0", lifespan=lifespan)


def get_today() -> date:
    """A dependency so that tests can move the date forward."""
    return date.today()


Db = Annotated[Session, Depends(get_session)]
Today = Annotated[date, Depends(get_today)]


@app.exception_handler(services.NotFound)
def handle_not_found(_: Request, error: services.NotFound) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=404)


@app.exception_handler(services.RuleBroken)
def handle_rule_broken(_: Request, error: services.RuleBroken) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.get("/api/dashboard", tags=["dashboard"])
def read_dashboard(db: Db, today: Today) -> DashboardOut:
    return services.dashboard(db, today)


@app.get("/api/books", tags=["books"], response_model=list[BookOut])
def list_books(db: Db, search: str = ""):
    return services.list_books(db, search.strip())


@app.post("/api/books", tags=["books"], response_model=BookOut, status_code=201)
def create_book(data: BookIn, db: Db):
    return services.create_book(db, data)


@app.get("/api/books/{book_id}", tags=["books"], response_model=BookOut)
def read_book(book_id: int, db: Db):
    return services.get_book(db, book_id)


@app.put("/api/books/{book_id}", tags=["books"], response_model=BookOut)
def update_book(book_id: int, data: BookIn, db: Db):
    return services.update_book(db, book_id, data)


@app.delete("/api/books/{book_id}", tags=["books"], status_code=204)
def delete_book(book_id: int, db: Db) -> None:
    services.delete_book(db, book_id)


@app.get("/api/members", tags=["members"])
def list_members(db: Db, search: str = "") -> list[MemberOut]:
    return services.list_members(db, search.strip())


@app.post("/api/members", tags=["members"], status_code=201)
def create_member(data: MemberIn, db: Db) -> MemberOut:
    return services.create_member(db, data)


@app.get("/api/members/{member_id}", tags=["members"])
def read_member(member_id: int, db: Db) -> MemberOut:
    return services.get_member(db, member_id)


@app.put("/api/members/{member_id}", tags=["members"])
def update_member(member_id: int, data: MemberIn, db: Db) -> MemberOut:
    return services.update_member(db, member_id, data)


@app.delete("/api/members/{member_id}", tags=["members"], status_code=204)
def delete_member(member_id: int, db: Db) -> None:
    services.delete_member(db, member_id)


@app.get("/api/loans", tags=["loans"])
def list_loans(
    db: Db, today: Today, status: services.LoanStatus = "all", member_id: int | None = None
) -> list[LoanOut]:
    return services.list_loans(db, today, status, member_id)


@app.post("/api/loans", tags=["loans"], status_code=201)
def borrow_book(data: BorrowIn, db: Db, today: Today) -> LoanOut:
    return services.borrow_book(db, data, today)


@app.post("/api/loans/{loan_id}/return", tags=["loans"])
def return_book(loan_id: int, db: Db, today: Today) -> LoanOut:
    return services.return_book(db, loan_id, today)


# Mounted last so that it does not hide the API routes.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="web")
