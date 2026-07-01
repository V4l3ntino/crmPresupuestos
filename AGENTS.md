# AGENTS.md

## Quickstart

```bash
cp .env.example .env
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8012
```

Or with Docker: `docker compose up --build`

## Architecture

- **Backend**: single-file FastAPI app in `app/main.py` (~450 lines) — all models, routes, DB, and PDF generation live here
- **Frontend**: vanilla HTML + CSS + JS in `frontend/`
- **Database**: SQLite at `data/demo2.sqlite3`, auto-created with seed data on startup
- **Port**: 8012 (non-default)

## Key quirks

- No linting, formatting, typechecking, or test infrastructure exists — don't look for `ruff`, `pytest`, `mypy`, etc.
- Frontend is served by FastAPI static mount: `/assets/*` -> `frontend/`; root `/` serves `frontend/index.html`
- DB schema is managed by raw SQL in `init_db()` at startup — no migrations, no Alembic
- Company fiscal data in `.env` is used for PDF generation (Spanish format: IVA, NIF/CIF)
- Quote numbering format: `Q-{year}-{id:04d}`

## Must know

- Adding a backend dependency: add to `requirements.txt` AND `Dockerfile`
- `.env` is gitignored — always use `.env.example` as template
- The `data/` directory is gitignored (local DB), but persisted via Docker volume in production
