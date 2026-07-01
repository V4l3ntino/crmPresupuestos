import os
import sqlite3
from io import BytesIO
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from pydantic import BaseModel, EmailStr, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DB_PATH = Path(os.getenv("DATABASE_PATH", ROOT / "data" / "demo2.sqlite3"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
DEFAULT_TAX_RATE = float(os.getenv("DEFAULT_TAX_RATE", "21"))
CURRENCY = os.getenv("CURRENCY", "EUR")
COMPANY = {
    "name": os.getenv("COMPANY_NAME", "Nova Digital Studio"),
    "tax_id": os.getenv("COMPANY_TAX_ID", "B00000000"),
    "email": os.getenv("COMPANY_EMAIL", "hola@example.com"),
    "phone": os.getenv("COMPANY_PHONE", "+34 600 000 000"),
    "address": os.getenv("COMPANY_ADDRESS", "Calle Demo 1, Madrid"),
}


class ClientIn(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    email: EmailStr
    company: str = Field(default="", max_length=140)
    phone: str = Field(default="", max_length=40)


class QuoteLineIn(BaseModel):
    description: str = Field(min_length=2, max_length=220)
    quantity: float = Field(gt=0)
    unit_price: float = Field(ge=0)


class ItemIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=2, max_length=220)
    unit_price: float = Field(ge=0)


class QuoteIn(BaseModel):
    client_id: int
    title: str = Field(min_length=3, max_length=180)
    valid_days: int = Field(default=15, ge=1, le=90)
    tax_rate: float = Field(default=DEFAULT_TAX_RATE, ge=0, le=100)
    lines: list[QuoteLineIn] = Field(min_length=1)
    notes: str = Field(default="", max_length=800)


class StatusIn(BaseModel):
    status: Literal["draft", "sent", "accepted", "rejected"]


app = FastAPI(title="Demo 2 - Presupuestos y CRM Comercial")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/assets", StaticFiles(directory=ROOT / "frontend"), name="assets")


@contextmanager
def db() -> Any:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def quote_number(quote_id: int) -> str:
    return f"Q-{datetime.utcnow().year}-{quote_id:04d}"


def now_iso() -> str:
    return datetime.utcnow().isoformat()


def ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def fetch_quote(conn: sqlite3.Connection, quote_id: int) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT q.*, c.name AS client_name, c.company, c.email, c.phone
        FROM quotes q
        JOIN clients c ON c.id = q.client_id
        WHERE q.id = ?
        """,
        (quote_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Presupuesto no encontrado")
    quote = row_to_dict(row)
    lines = conn.execute("SELECT * FROM quote_lines WHERE quote_id = ? ORDER BY id", (quote_id,)).fetchall()
    quote["lines"] = [row_to_dict(line) for line in lines]
    return quote


def save_quote(conn: sqlite3.Connection, payload: QuoteIn, quote_id: int | None = None) -> dict[str, Any]:
    client = conn.execute("SELECT id FROM clients WHERE id = ?", (payload.client_id,)).fetchone()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")

    subtotal = round(sum(line.quantity * line.unit_price for line in payload.lines), 2)
    tax_amount = round(subtotal * payload.tax_rate / 100, 2)
    total = round(subtotal + tax_amount, 2)

    if quote_id is None:
        cursor = conn.execute(
            """
            INSERT INTO quotes (
                client_id, title, valid_days, tax_rate, subtotal, tax_amount, total, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.client_id,
                payload.title,
                payload.valid_days,
                payload.tax_rate,
                subtotal,
                tax_amount,
                total,
                payload.notes,
                now_iso(),
                now_iso(),
            ),
        )
        quote_id = cursor.lastrowid
        number = quote_number(quote_id)
        conn.execute("UPDATE quotes SET number = ? WHERE id = ?", (number, quote_id))
    else:
        current = conn.execute("SELECT id, number FROM quotes WHERE id = ?", (quote_id,)).fetchone()
        if not current:
            raise HTTPException(status_code=404, detail="Presupuesto no encontrado")
        number = current["number"]
        conn.execute(
            """
            UPDATE quotes
            SET client_id = ?, title = ?, valid_days = ?, tax_rate = ?, subtotal = ?,
                tax_amount = ?, total = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload.client_id,
                payload.title,
                payload.valid_days,
                payload.tax_rate,
                subtotal,
                tax_amount,
                total,
                payload.notes,
                now_iso(),
                quote_id,
            ),
        )
        conn.execute("DELETE FROM quote_lines WHERE quote_id = ?", (quote_id,))

    conn.executemany(
        "INSERT INTO quote_lines (quote_id, description, quantity, unit_price, total) VALUES (?, ?, ?, ?, ?)",
        [(quote_id, line.description, line.quantity, line.unit_price, round(line.quantity * line.unit_price, 2)) for line in payload.lines],
    )
    return {"id": quote_id, "number": number, "subtotal": subtotal, "tax_amount": tax_amount, "total": total, "currency": CURRENCY}


def init_db() -> None:
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                company TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                unit_price REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS quotes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                number TEXT NOT NULL DEFAULT '',
                client_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                valid_days INTEGER NOT NULL,
                tax_rate REAL NOT NULL,
                subtotal REAL NOT NULL,
                tax_amount REAL NOT NULL,
                total REAL NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'draft',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT '',
                sent_at TEXT NOT NULL DEFAULT '',
                accepted_at TEXT NOT NULL DEFAULT '',
                rejected_at TEXT NOT NULL DEFAULT '',
                FOREIGN KEY(client_id) REFERENCES clients(id)
            );
            CREATE TABLE IF NOT EXISTS quote_lines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quote_id INTEGER NOT NULL,
                description TEXT NOT NULL,
                quantity REAL NOT NULL,
                unit_price REAL NOT NULL,
                total REAL NOT NULL,
                FOREIGN KEY(quote_id) REFERENCES quotes(id)
            );
            """
        )
        ensure_column(conn, "quotes", "updated_at", "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "quotes", "sent_at", "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "quotes", "accepted_at", "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "quotes", "rejected_at", "TEXT NOT NULL DEFAULT ''")
        if conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO items (name, description, unit_price) VALUES (?, ?, ?)",
                [
                    ("Web corporativa", "Diseño e implementación de web profesional", 950),
                    ("Automatización interna", "Workflow para reducir tareas manuales", 680),
                    ("Mantenimiento mensual", "Soporte, mejoras y monitorización básica", 180),
                ],
            )
        if conn.execute("SELECT COUNT(*) FROM clients").fetchone()[0] == 0:
            conn.execute(
                "INSERT INTO clients (name, email, company, phone, created_at) VALUES (?, ?, ?, ?, ?)",
                ("Cliente Demo", "cliente@example.com", "Negocio Local SL", "+34 600 000 000", datetime.utcnow().isoformat()),
            )


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "index.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "database": str(DB_PATH), "currency": CURRENCY}


@app.get("/api/settings")
def settings() -> dict[str, Any]:
    return {"currency": CURRENCY, "tax_rate": DEFAULT_TAX_RATE, "company": COMPANY}


@app.get("/api/clients")
def list_clients() -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute("SELECT * FROM clients ORDER BY created_at DESC").fetchall()
    return [row_to_dict(row) for row in rows]


@app.post("/api/clients", status_code=201)
def create_client(payload: ClientIn) -> dict[str, Any]:
    with db() as conn:
        cursor = conn.execute(
            "INSERT INTO clients (name, email, company, phone, created_at) VALUES (?, ?, ?, ?, ?)",
            (payload.name, payload.email, payload.company, payload.phone, datetime.utcnow().isoformat()),
        )
    return {"id": cursor.lastrowid}


@app.get("/api/items")
def list_items() -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute("SELECT * FROM items ORDER BY unit_price").fetchall()
    return [row_to_dict(row) for row in rows]


@app.post("/api/items", status_code=201)
def create_item(payload: ItemIn) -> dict[str, Any]:
    with db() as conn:
        cursor = conn.execute(
            "INSERT INTO items (name, description, unit_price) VALUES (?, ?, ?)",
            (payload.name, payload.description, payload.unit_price),
        )
    return {"id": cursor.lastrowid}


@app.delete("/api/items/{item_id}", status_code=204)
def delete_item(item_id: int) -> None:
    with db() as conn:
        item = conn.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="Plantilla no encontrada")
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))


@app.get("/api/quotes")
def list_quotes() -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            """
            SELECT q.*, c.name AS client_name, c.company, c.email, c.phone
            FROM quotes q
            JOIN clients c ON c.id = q.client_id
            ORDER BY q.created_at DESC
            """
        ).fetchall()
        quotes = [row_to_dict(row) for row in rows]
        for quote in quotes:
            line_rows = conn.execute("SELECT * FROM quote_lines WHERE quote_id = ?", (quote["id"],)).fetchall()
            quote["lines"] = [row_to_dict(row) for row in line_rows]
    return quotes


@app.get("/api/quotes/{quote_id}")
def get_quote(quote_id: int) -> dict[str, Any]:
    with db() as conn:
        return fetch_quote(conn, quote_id)


@app.post("/api/quotes", status_code=201)
def create_quote(payload: QuoteIn) -> dict[str, Any]:
    with db() as conn:
        return save_quote(conn, payload)


@app.put("/api/quotes/{quote_id}")
def update_quote(quote_id: int, payload: QuoteIn) -> dict[str, Any]:
    with db() as conn:
        return save_quote(conn, payload, quote_id)


@app.patch("/api/quotes/{quote_id}/status")
def update_quote_status(quote_id: int, payload: StatusIn) -> dict[str, Any]:
    timestamp = now_iso()
    with db() as conn:
        cursor = conn.execute(
            """
            UPDATE quotes
            SET status = ?,
                sent_at = ?,
                accepted_at = ?,
                rejected_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                payload.status,
                timestamp if payload.status == "sent" else "",
                timestamp if payload.status == "accepted" else "",
                timestamp if payload.status == "rejected" else "",
                timestamp,
                quote_id,
            ),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Presupuesto no encontrado")
    return {"id": quote_id, "status": payload.status}


@app.get("/api/quotes/{quote_id}/pdf")
def quote_pdf(quote_id: int) -> Response:
    with db() as conn:
        quote = fetch_quote(conn, quote_id)

    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
    styles = getSampleStyleSheet()
    story: list[Any] = []
    story.append(Paragraph(f"<b>{COMPANY['name']}</b>", styles["Title"]))
    story.append(Paragraph(f"{COMPANY['tax_id']} · {COMPANY['email']} · {COMPANY['phone']}", styles["Normal"]))
    story.append(Paragraph(COMPANY["address"], styles["Normal"]))
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph(f"<b>{quote['number']} · {quote['title']}</b>", styles["Heading1"]))
    story.append(Paragraph(f"Cliente: {quote['client_name']} · {quote['company'] or quote['email']}", styles["Normal"]))
    story.append(Paragraph(f"Validez: {quote['valid_days']} días · Estado: {quote['status']}", styles["Normal"]))
    story.append(Spacer(1, 6 * mm))

    rows = [["Concepto", "Cantidad", "Precio", "Total"]]
    for line in quote["lines"]:
        rows.append([line["description"], f"{line['quantity']:g}", f"{line['unit_price']:.2f} {CURRENCY}", f"{line['total']:.2f} {CURRENCY}"])
    rows.extend(
        [
            ["", "", "Subtotal", f"{quote['subtotal']:.2f} {CURRENCY}"],
            ["", "", "IVA", f"{quote['tax_amount']:.2f} {CURRENCY}"],
            ["", "", "Total", f"{quote['total']:.2f} {CURRENCY}"],
        ]
    )
    table = Table(rows, colWidths=[86 * mm, 24 * mm, 32 * mm, 32 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243447")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d8d2c6")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("FONTNAME", (2, -1), (-1, -1), "Helvetica-Bold"),
                ("BACKGROUND", (2, -1), (-1, -1), colors.HexColor("#f4f8f7")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(table)
    if quote["notes"]:
        story.append(Spacer(1, 8 * mm))
        story.append(Paragraph("<b>Notas y condiciones</b>", styles["Heading2"]))
        story.append(Paragraph(quote["notes"], styles["Normal"]))
    document.build(story)
    return Response(
        buffer.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{quote["number"]}.pdf"'},
    )


@app.delete("/api/quotes/{quote_id}", status_code=204)
def delete_quote(quote_id: int) -> None:
    with db() as conn:
        quote = conn.execute("SELECT id FROM quotes WHERE id = ?", (quote_id,)).fetchone()
        if not quote:
            raise HTTPException(status_code=404, detail="Presupuesto no encontrado")
        conn.execute("DELETE FROM quote_lines WHERE quote_id = ?", (quote_id,))
        conn.execute("DELETE FROM quotes WHERE id = ?", (quote_id,))
