import os
import sqlite3
import json
from html import escape
from io import BytesIO
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from urllib.error import URLError
from urllib.request import Request, urlopen

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from dotenv import load_dotenv
from pydantic import BaseModel, EmailStr, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DB_PATH = Path(os.getenv("DATABASE_PATH", ROOT / "data" / "demo2.sqlite3"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
DEFAULT_TAX_RATE = float(os.getenv("DEFAULT_TAX_RATE", "21"))
CURRENCY = os.getenv("CURRENCY", "EUR")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "120"))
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
    quantity: int = Field(gt=0)
    unit_price: float = Field(ge=0)


class ItemIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=2, max_length=220)
    unit_price: float = Field(ge=0)


class QuoteIn(BaseModel):
    client_id: int
    title: str = Field(min_length=3, max_length=180)
    delivery_date: str = Field(min_length=10, max_length=10)
    tax_rate: float = Field(default=DEFAULT_TAX_RATE, ge=0, le=100)
    lines: list[QuoteLineIn] = Field(min_length=1)
    notes: str = Field(default="", max_length=800)


class StatusIn(BaseModel):
    status: Literal["draft", "sent", "accepted", "rejected"]


class AiPromptIn(BaseModel):
    ids: list[int] = Field(default_factory=list)
    status: str = Field(default="")
    q: str = Field(default="")


class AiChatIn(AiPromptIn):
    message: str = Field(min_length=1, max_length=1000)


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


def validate_delivery_date(value: str) -> str:
    try:
        selected = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Fecha de entrega no válida") from exc
    if selected < datetime.utcnow().date():
        raise HTTPException(status_code=422, detail="La fecha de entrega no puede estar en el pasado")
    return value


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


def quote_matches_search(quote: dict[str, Any], term: str) -> bool:
    if not term:
        return True
    haystack = " ".join(
        [
            str(quote.get("number", "")),
            str(quote.get("title", "")),
            str(quote.get("client_name", "")),
            str(quote.get("company", "")),
            str(quote.get("email", "")),
            str(quote.get("notes", "")),
            *[str(line.get("description", "")) for line in quote.get("lines", [])],
        ]
    ).lower()
    return term.lower() in haystack


def fetch_quotes(conn: sqlite3.Connection, ids: str = "", status: str = "", q: str = "") -> list[dict[str, Any]]:
    params: list[Any] = []
    clauses: list[str] = []
    if ids:
        quote_ids = [int(item) for item in ids.split(",") if item.strip().isdigit()]
        if quote_ids:
            clauses.append(f"q.id IN ({','.join('?' for _ in quote_ids)})")
            params.extend(quote_ids)
    if status:
        clauses.append("q.status = ?")
        params.append(status)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT q.*, c.name AS client_name, c.company, c.email, c.phone
        FROM quotes q
        JOIN clients c ON c.id = q.client_id
        {where}
        ORDER BY q.created_at DESC
        """,
        params,
    ).fetchall()
    quotes = [row_to_dict(row) for row in rows]
    for quote in quotes:
        line_rows = conn.execute("SELECT * FROM quote_lines WHERE quote_id = ? ORDER BY id", (quote["id"],)).fetchall()
        quote["lines"] = [row_to_dict(row) for row in line_rows]
    return [quote for quote in quotes if quote_matches_search(quote, q)]


def quote_context(quotes: list[dict[str, Any]]) -> str:
    blocks = []
    for quote in quotes:
        lines = "; ".join(f"{line['description']} ({line['quantity']} x {line['unit_price']} {CURRENCY})" for line in quote["lines"])
        blocks.append(
            f"{quote['number']} | {quote['title']} | {quote['client_name']} | {quote['status']} | "
            f"{quote['total']:.2f} {CURRENCY} | entrega {quote.get('delivery_date') or 'sin fecha'} | {lines}"
        )
    return "\n".join(blocks)


def quote_payload_context(conn: sqlite3.Connection, payload: QuoteIn) -> tuple[str, str]:
    validate_delivery_date(payload.delivery_date)
    client = conn.execute("SELECT * FROM clients WHERE id = ?", (payload.client_id,)).fetchone()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    subtotal = round(sum(line.quantity * line.unit_price for line in payload.lines), 2)
    tax_amount = round(subtotal * payload.tax_rate / 100, 2)
    total = round(subtotal + tax_amount, 2)
    line_context = "; ".join(
        f"{line.description} ({line.quantity} x {line.unit_price:.2f} {CURRENCY} = {line.quantity * line.unit_price:.2f} {CURRENCY})"
        for line in payload.lines
    )
    client_name = client["name"]
    context = (
        f"Borrador | {payload.title} | {client_name} | entrega {payload.delivery_date} | "
        f"subtotal {subtotal:.2f} {CURRENCY} | IVA {tax_amount:.2f} {CURRENCY} | total {total:.2f} {CURRENCY} | "
        f"conceptos: {line_context} | notas: {payload.notes or 'Sin notas'}"
    )
    return context, client_name


def ollama_generate(prompt: str, fallback: str) -> str:
    data = json.dumps({"model": OLLAMA_MODEL, "prompt": prompt, "stream": False}).encode()
    request = Request(OLLAMA_URL, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(request, timeout=OLLAMA_TIMEOUT) as response:
            payload = json.loads(response.read().decode())
            return (payload.get("response") or fallback).strip()
    except (OSError, URLError, TimeoutError, json.JSONDecodeError):
        return fallback


def ollama_stream(prompt: str, fallback: str) -> Any:
    data = json.dumps({"model": OLLAMA_MODEL, "prompt": prompt, "stream": True}).encode()
    request = Request(OLLAMA_URL, data=data, headers={"Content-Type": "application/json"}, method="POST")
    emitted = False
    try:
        with urlopen(request, timeout=OLLAMA_TIMEOUT) as response:
            for line in response:
                if not line.strip():
                    continue
                payload = json.loads(line.decode())
                chunk = payload.get("response", "")
                if chunk:
                    emitted = True
                    yield chunk
                if payload.get("done"):
                    break
    except (OSError, URLError, TimeoutError, json.JSONDecodeError):
        if not emitted:
            yield fallback


def render_quotes_pdf(quotes: list[dict[str, Any]]) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
    styles = getSampleStyleSheet()
    story: list[Any] = []
    for index, quote in enumerate(quotes):
        if index:
            story.append(PageBreak())
        story.append(Paragraph(f"<b>{escape(COMPANY['name'])}</b>", styles["Title"]))
        story.append(Paragraph(f"{escape(COMPANY['tax_id'])} · {escape(COMPANY['email'])} · {escape(COMPANY['phone'])}", styles["Normal"]))
        story.append(Paragraph(escape(COMPANY["address"]), styles["Normal"]))
        story.append(Spacer(1, 10 * mm))
        story.append(Paragraph(f"<b>{escape(quote['number'])} · {escape(quote['title'])}</b>", styles["Heading1"]))
        story.append(Paragraph(f"Cliente: {escape(quote['client_name'])} · {escape(quote['company'] or quote['email'])}", styles["Normal"]))
        story.append(Paragraph(f"Entrega: {escape(quote.get('delivery_date') or 'Sin fecha')} · Estado: {escape(quote['status'])}", styles["Normal"]))
        story.append(Spacer(1, 6 * mm))

        rows = [["Concepto", "Cantidad", "Precio", "Total"]]
        for line in quote["lines"]:
            rows.append([escape(line["description"]), f"{int(line['quantity'])}", f"{line['unit_price']:.2f} {CURRENCY}", f"{line['total']:.2f} {CURRENCY}"])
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
            story.append(Paragraph(escape(quote["notes"]), styles["Normal"]))
    document.build(story)
    return buffer.getvalue()


def save_quote(conn: sqlite3.Connection, payload: QuoteIn, quote_id: int | None = None) -> dict[str, Any]:
    client = conn.execute("SELECT id FROM clients WHERE id = ?", (payload.client_id,)).fetchone()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    validate_delivery_date(payload.delivery_date)

    subtotal = round(sum(line.quantity * line.unit_price for line in payload.lines), 2)
    tax_amount = round(subtotal * payload.tax_rate / 100, 2)
    total = round(subtotal + tax_amount, 2)

    if quote_id is None:
        cursor = conn.execute(
            """
            INSERT INTO quotes (
                client_id, title, valid_days, delivery_date, tax_rate, subtotal, tax_amount, total, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.client_id,
                payload.title,
                15,
                payload.delivery_date,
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
            SET client_id = ?, title = ?, delivery_date = ?, tax_rate = ?, subtotal = ?,
                tax_amount = ?, total = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload.client_id,
                payload.title,
                payload.delivery_date,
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
                delivery_date TEXT NOT NULL DEFAULT '',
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
                quantity INTEGER NOT NULL,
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
        ensure_column(conn, "quotes", "delivery_date", "TEXT NOT NULL DEFAULT ''")
        default_delivery = (datetime.utcnow().date() + timedelta(days=15)).isoformat()
        conn.execute("UPDATE quotes SET delivery_date = ? WHERE delivery_date = ''", (default_delivery,))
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
        return fetch_quotes(conn)


@app.get("/api/quotes/{quote_id:int}")
def get_quote(quote_id: int) -> dict[str, Any]:
    with db() as conn:
        return fetch_quote(conn, quote_id)


@app.post("/api/quotes", status_code=201)
def create_quote(payload: QuoteIn) -> dict[str, Any]:
    with db() as conn:
        return save_quote(conn, payload)


@app.put("/api/quotes/{quote_id:int}")
def update_quote(quote_id: int, payload: QuoteIn) -> dict[str, Any]:
    with db() as conn:
        return save_quote(conn, payload, quote_id)


@app.patch("/api/quotes/{quote_id:int}/status")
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


@app.get("/api/quotes/{quote_id:int}/pdf")
def quote_pdf(quote_id: int) -> Response:
    with db() as conn:
        quote = fetch_quote(conn, quote_id)
    return Response(
        render_quotes_pdf([quote]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{quote["number"]}.pdf"'},
    )


@app.get("/api/quotes/{quote_id:int}/excel")
def quote_excel(quote_id: int) -> Response:
    return quotes_excel(ids=str(quote_id))


@app.get("/api/quotes/pdf")
def quotes_pdf(ids: str = "", status: str = "", q: str = "") -> Response:
    with db() as conn:
        quotes = fetch_quotes(conn, ids=ids, status=status, q=q)
    if not quotes:
        raise HTTPException(status_code=404, detail="No hay presupuestos para exportar")
    return Response(
        render_quotes_pdf(quotes),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="presupuestos-filtrados.pdf"'},
    )


@app.get("/api/quotes/excel")
def quotes_excel(ids: str = "", status: str = "", q: str = "") -> Response:
    with db() as conn:
        quotes = fetch_quotes(conn, ids=ids, status=status, q=q)
    if not quotes:
        raise HTTPException(status_code=404, detail="No hay presupuestos para exportar")

    workbook = Workbook()
    summary = workbook.active
    summary.title = "Resumen"
    headers = ["Numero", "Titulo", "Cliente", "Empresa", "Estado", "Entrega", "Subtotal", "IVA", "Total"]
    summary.append(headers)
    for cell in summary[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="243447")
    for quote in quotes:
        summary.append(
            [
                quote["number"],
                quote["title"],
                quote["client_name"],
                quote["company"],
                quote["status"],
                quote.get("delivery_date", ""),
                quote["subtotal"],
                quote["tax_amount"],
                quote["total"],
            ]
        )

    lines = workbook.create_sheet("Conceptos")
    lines.append(["Presupuesto", "Concepto", "Cantidad", "Precio", "Total"])
    for cell in lines[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1f6f64")
    for quote in quotes:
        for line in quote["lines"]:
            lines.append([quote["number"], line["description"], int(line["quantity"]), line["unit_price"], line["total"]])

    clients = workbook.create_sheet("Clientes")
    clients.append(["Cliente", "Empresa", "Email", "Telefono", "Presupuesto", "Total"])
    for cell in clients[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="3f66a3")
    for quote in quotes:
        clients.append([quote["client_name"], quote["company"], quote["email"], quote["phone"], quote["number"], quote["total"]])

    for sheet in workbook.worksheets:
        for column in sheet.columns:
            width = max(len(str(cell.value or "")) for cell in column)
            sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 12), 42)

    buffer = BytesIO()
    workbook.save(buffer)
    return Response(
        buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="presupuestos-filtrados.xlsx"'},
    )


@app.post("/api/ai/analyze")
def ai_analyze(payload: AiPromptIn) -> dict[str, str]:
    with db() as conn:
        quotes = fetch_quotes(conn, ids=",".join(str(item) for item in payload.ids), status=payload.status, q=payload.q)
    context = quote_context(quotes)
    total = sum(float(quote["total"]) for quote in quotes)
    accepted = sum(1 for quote in quotes if quote["status"] == "accepted")
    fallback = (
        f"Analisis local: hay {len(quotes)} presupuesto(s), {accepted} aceptado(s) y un importe visible de {total:.2f} {CURRENCY}. "
        "Prioriza contactar oportunidades enviadas, cerrar fechas de entrega y revisar presupuestos rechazados para ajustar propuesta."
    )
    prompt = (
        "Actua como consultor comercial senior dentro de un CRM de presupuestos. "
        f"Hay exactamente {len(quotes)} presupuestos visibles, {accepted} aceptados, con un importe total de {total:.2f} {CURRENCY}. "
        "Analiza estos presupuestos filtrados en espanol usando SOLO los datos reales que te doy. "
        "NO uses '[insertar...]' ni placeholders ni texto generico. Escribe numeros reales del contexto. "
        "Devuelve una respuesta clara con estas secciones: Resumen rapido, Presupuestos prioritarios, Riesgos, Siguiente accion. "
        "En prioridades, ordena por probabilidad de cierre, estado, importe, antiguedad y fecha de entrega. "
        "Usa bullets accionables y tono directo:\n\n"
        f"{context or 'No hay datos visibles.'}"
    )
    return {"text": ollama_generate(prompt, fallback)}


@app.post("/api/ai/analyze/stream")
def ai_analyze_stream(payload: AiPromptIn) -> StreamingResponse:
    with db() as conn:
        quotes = fetch_quotes(conn, ids=",".join(str(item) for item in payload.ids), status=payload.status, q=payload.q)
    context = quote_context(quotes)
    total = sum(float(quote["total"]) for quote in quotes)
    accepted = sum(1 for quote in quotes if quote["status"] == "accepted")
    fallback = (
        f"Analisis local: hay {len(quotes)} presupuesto(s), {accepted} aceptado(s) y un importe visible de {total:.2f} {CURRENCY}. "
        "Prioriza contactar oportunidades enviadas, cerrar fechas de entrega y revisar presupuestos rechazados para ajustar propuesta."
    )
    prompt = (
        "Actua como consultor comercial senior dentro de un CRM de presupuestos. "
        f"Hay exactamente {len(quotes)} presupuestos visibles, {accepted} aceptados, con un importe total de {total:.2f} {CURRENCY}. "
        "Analiza estos presupuestos filtrados en espanol usando SOLO los datos reales que te doy. "
        "NO uses '[insertar...]' ni placeholders ni texto generico. Escribe numeros reales del contexto. "
        "Devuelve markdown claro con secciones: ## Resumen rapido, ## Presupuestos prioritarios, ## Riesgos, ## Siguiente accion. "
        "En prioridades, ordena por probabilidad de cierre, estado, importe, antiguedad y fecha de entrega. "
        "Usa bullets accionables y tono directo:\n\n"
        f"{context or 'No hay datos visibles.'}"
    )
    return StreamingResponse(ollama_stream(prompt, fallback), media_type="text/plain; charset=utf-8")


@app.post("/api/ai/chat")
def ai_chat(payload: AiChatIn) -> StreamingResponse:
    with db() as conn:
        quotes = fetch_quotes(conn, ids=",".join(str(item) for item in payload.ids), status=payload.status, q=payload.q)
    context = quote_context(quotes)
    fallback = "No he podido generar una respuesta con Ollama ahora mismo. Revisa que el servicio local esté activo."
    prompt = (
        "Eres el asistente comercial integrado en un CRM de presupuestos. Responde en español, en markdown limpio, "
        "con recomendaciones prácticas y sin inventar datos que no estén en el contexto. "
        "Contexto de presupuestos visibles:\n"
        f"{context or 'No hay presupuestos visibles.'}\n\n"
        f"Pregunta del usuario: {payload.message}"
    )
    return StreamingResponse(ollama_stream(prompt, fallback), media_type="text/plain; charset=utf-8")


@app.post("/api/ai/quote-draft-summary/stream")
def ai_quote_draft_summary_stream(payload: QuoteIn) -> StreamingResponse:
    with db() as conn:
        context, client_name = quote_payload_context(conn, payload)
    fallback = f"Resumen del presupuesto para {client_name}: propuesta por revisar con entrega prevista el {payload.delivery_date}."
    prompt = (
        "Redacta las notas de este presupuesto en español como si fuera un texto escrito por un comercial. "
        "IMPORTANTE: NO incluyas encabezados de ningún tipo (ni 'Resumen para cliente', ni 'Valor principal', ni 'Importe y entrega', ni 'Siguiente paso', ni ningun otro). "
        "NO uses markdown, ni asteriscos, ni guiones, ni numeros con punto. "
        "Escribe en 3 o 4 parrafos naturales y fluidos, como si fuera un texto real de condiciones comerciales. "
        "Incluye: que incluye la propuesta, el importe total y plazo de entrega, y un cierre que sea una afirmacion o propuesta, nunca una pregunta. "
        "No termines con una pregunta.\n\n"
        f"{context}"
    )
    return StreamingResponse(ollama_stream(prompt, fallback), media_type="text/plain; charset=utf-8")


@app.post("/api/quotes/{quote_id:int}/ai-summary")
def ai_quote_summary(quote_id: int) -> dict[str, str]:
    with db() as conn:
        quote = fetch_quote(conn, quote_id)
    fallback = (
        f"{quote['number']} resume una propuesta para {quote['client_name']} por {quote['total']:.2f} {CURRENCY}, "
        f"con entrega prevista el {quote.get('delivery_date') or 'sin fecha cerrada'}."
    )
    prompt = (
        "Resume este presupuesto en espanol para que un cliente lo entienda rapido. Usa 3 frases y destaca valor, importe y siguiente paso:\n\n"
        f"{quote_context([quote])}"
    )
    return {"text": ollama_generate(prompt, fallback)}


@app.post("/api/quotes/{quote_id:int}/ai-summary/stream")
def ai_quote_summary_stream(quote_id: int) -> StreamingResponse:
    with db() as conn:
        quote = fetch_quote(conn, quote_id)
    fallback = (
        f"{quote['number']} resume una propuesta para {quote['client_name']} por {quote['total']:.2f} {CURRENCY}, "
        f"con entrega prevista el {quote.get('delivery_date') or 'sin fecha cerrada'}."
    )
    prompt = (
        "Resume este presupuesto en espanol para que un cliente lo entienda rapido. Usa markdown breve, 3 frases, "
        "y destaca valor, importe y siguiente paso:\n\n"
        f"{quote_context([quote])}"
    )
    return StreamingResponse(ollama_stream(prompt, fallback), media_type="text/plain; charset=utf-8")


@app.post("/api/quotes/{quote_id:int}/ai-followup")
def ai_quote_followup(quote_id: int) -> dict[str, str]:
    with db() as conn:
        quote = fetch_quote(conn, quote_id)
    fallback = (
        f"Hola {quote['client_name']}, te escribo para saber si has podido revisar el presupuesto {quote['number']}. "
        "Si te encaja, puedo resolver dudas y dejar cerrados los siguientes pasos."
    )
    prompt = (
        "Redacta un email breve de seguimiento en espanol para este presupuesto. Tono cercano, profesional y orientado a cierre:\n\n"
        f"{quote_context([quote])}"
    )
    return {"text": ollama_generate(prompt, fallback)}


@app.post("/api/quotes/{quote_id:int}/ai-followup/stream")
def ai_quote_followup_stream(quote_id: int) -> StreamingResponse:
    with db() as conn:
        quote = fetch_quote(conn, quote_id)
    fallback = (
        f"Hola {quote['client_name']}, te escribo para saber si has podido revisar el presupuesto {quote['number']}. "
        "Si te encaja, puedo resolver dudas y dejar cerrados los siguientes pasos."
    )
    prompt = (
        "Redacta un email breve de seguimiento en espanol para este presupuesto. "
        "Tono cercano, profesional y orientado a cierre. Devuelve solo el email, sin explicaciones:\n\n"
        f"{quote_context([quote])}"
    )
    return StreamingResponse(ollama_stream(prompt, fallback), media_type="text/plain; charset=utf-8")


@app.delete("/api/quotes/{quote_id:int}", status_code=204)
def delete_quote(quote_id: int) -> None:
    with db() as conn:
        quote = conn.execute("SELECT id FROM quotes WHERE id = ?", (quote_id,)).fetchone()
        if not quote:
            raise HTTPException(status_code=404, detail="Presupuesto no encontrado")
        conn.execute("DELETE FROM quote_lines WHERE quote_id = ?", (quote_id,))
        conn.execute("DELETE FROM quotes WHERE id = ?", (quote_id,))
