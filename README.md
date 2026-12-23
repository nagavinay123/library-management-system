# Library Management System

A web application for running a small library: manage books and members, lend and return books, and track overdue loans and fines.

**Built with:** Python, FastAPI, SQLAlchemy, MySQL, and plain HTML, CSS and JavaScript.

![Loans page showing current and overdue loans](docs/loans.png)

## Features

- Add, edit, search and delete books, with a count of available copies
- Add, edit, search and delete members, with the number of books each has borrowed
- Lend and return books, with due dates and automatic fines for late returns
- Summary of titles, copies, members, current loans and overdue loans
- REST API with interactive documentation

### Library rules

- A member can have 3 books at a time, for 14 days each. Late returns cost 0.50 per day. All three values can be changed in `.env`.
- Inactive members cannot borrow, and nobody can borrow two copies of the same book.
- Books and members with loan history cannot be deleted, so the history stays complete.
- Rows are locked while lending, so two people cannot borrow the last copy at the same moment.

## Run it

You need Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 1. Set up MySQL

Copy `.env.example` to `.env` and replace `change-me` in both places. If your password has symbols such as `@` or `/`, URL-encode them in `DATABASE_URL`.

With Docker, start MySQL with:

```bash
docker compose up -d
```

With your own MySQL server, create the database and user instead:

```sql
CREATE DATABASE library CHARACTER SET utf8mb4;
CREATE USER 'library'@'localhost' IDENTIFIED BY 'your-password';
GRANT ALL ON library.* TO 'library'@'localhost';
```

To try the app without MySQL, skip this step. It then uses a local SQLite file, `library.db`.

### 2. Start the app

```bash
python -m app.seed               # optional sample data
uvicorn app.main:app --reload
```

Open <http://localhost:8000> for the app, or <http://localhost:8000/docs> for the API documentation. Tables are created on first start.

## API

| Method | Path | Purpose |
|---|---|---|
| GET, POST | `/api/books` | List or search (`?search=`), add |
| GET, PUT, DELETE | `/api/books/{id}` | Read, edit, delete |
| GET, POST | `/api/members` | List or search (`?search=`), add |
| GET, PUT, DELETE | `/api/members/{id}` | Read, edit, delete |
| GET, POST | `/api/loans` | List (`?status=active\|overdue\|returned\|all`, `?member_id=`), lend |
| POST | `/api/loans/{id}/return` | Return a book |
| GET | `/api/dashboard` | Summary counts |

## Tests

```bash
pytest
```

Tests use in-memory SQLite. Set `TEST_DATABASE_URL` to an **empty** MySQL database to run them there too, including the test for simultaneous loans. The test tables are dropped afterwards. GitHub Actions runs both.

## Project structure

```
app/
  main.py        API routes
  services.py    library rules
  models.py      database tables
  schemas.py     request and response validation
  database.py    database connection
  config.py      settings
  seed.py        sample data
  static/        web page
tests/           API tests
```

## Limitations

There is no login, so anyone who can open the app can change records. Run it on your own computer, and add authentication before putting it on a public server.
