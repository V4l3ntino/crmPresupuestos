import json
import os
from contextlib import suppress
from datetime import datetime
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Any, Literal
from urllib.error import URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from pydantic import BaseModel, EmailStr, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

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


class QuoteSnapshotLineIn(BaseModel):
    description: str
    quantity: int
    unit_price: float
    total: float = 0


class QuoteSnapshotIn(BaseModel):
    id: int | None = None
    number: str = ""
    client_id: int = 0
    client_name: str = ""
    company: str = ""
    email: str = ""
    phone: str = ""
    title: str = ""
    valid_days: int = 15
    delivery_date: str = ""
    tax_rate: float = DEFAULT_TAX_RATE
    subtotal: float = 0
    tax_amount: float = 0
    total: float = 0
    notes: str = ""
    status: Literal["draft", "sent", "accepted", "rejected"] = "draft"
    created_at: str = ""
    updated_at: str = ""
    sent_at: str = ""
    accepted_at: str = ""
    rejected_at: str = ""
    lines: list[QuoteSnapshotLineIn] = Field(default_factory=list)


class QuotesPayloadIn(BaseModel):
    quotes: list[QuoteSnapshotIn] = Field(default_factory=list)


class AiAnalyzeIn(QuotesPayloadIn):
    pass


class AiChatIn(QuotesPayloadIn):
    message: str = Field(min_length=1, max_length=1000)


app = FastAPI(title="Demo 2 - Presupuestos y CRM Comercial")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/assets", StaticFiles(directory=ROOT / "frontend"), name="assets")


def now_iso() -> str:
    return datetime.utcnow().isoformat()


def as_dict(item: Any) -> dict[str, Any]:
    if isinstance(item, BaseModel):
        return item.model_dump()
    return dict(item)


def quote_number(quote_id: int) -> str:
    return f"Q-{datetime.utcnow().year}-{quote_id:04d}"


def validate_delivery_date(value: str) -> str:
    try:
        selected = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Fecha de entrega no válida") from exc
    if selected < datetime.utcnow().date():
        raise HTTPException(status_code=422, detail="La fecha de entrega no puede estar en el pasado")
    return value


def line_total(line: dict[str, Any]) -> float:
    total = line.get("total")
    if total not in (None, ""):
        return round(float(total), 2)
    return round(float(line.get("quantity", 0)) * float(line.get("unit_price", 0)), 2)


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


def quote_context(quotes: list[dict[str, Any]]) -> str:
    blocks = []
    for quote in quotes:
        lines = "; ".join(
            f"{line['description']} ({line['quantity']} x {line['unit_price']} {CURRENCY})"
            for line in quote.get("lines", [])
        )
        blocks.append(
            f"{quote.get('number', '')} | {quote.get('title', '')} | {quote.get('client_name', '')} | {quote.get('status', '')} | "
            f"{float(quote.get('total', 0)):.2f} {CURRENCY} | entrega {quote.get('delivery_date') or 'sin fecha'} | {lines}"
        )
    return "\n".join(blocks)


def quote_payload_context(payload: QuoteIn) -> tuple[str, str]:
    validate_delivery_date(payload.delivery_date)
    subtotal = round(sum(line.quantity * line.unit_price for line in payload.lines), 2)
    tax_amount = round(subtotal * payload.tax_rate / 100, 2)
    total = round(subtotal + tax_amount, 2)
    line_context = "; ".join(
        f"{line.description} ({line.quantity} x {line.unit_price:.2f} {CURRENCY} = {line.quantity * line.unit_price:.2f} {CURRENCY})"
        for line in payload.lines
    )
    context = (
        f"Borrador | {payload.title} | cliente {payload.client_id} | entrega {payload.delivery_date} | "
        f"subtotal {subtotal:.2f} {CURRENCY} | IVA {tax_amount:.2f} {CURRENCY} | total {total:.2f} {CURRENCY} | "
        f"conceptos: {line_context} | notas: {payload.notes or 'Sin notas'}"
    )
    return context, f"Cliente {payload.client_id}"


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
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )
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
        story.append(Paragraph(f"Cliente: {escape(quote.get('client_name', ''))} · {escape(quote.get('company') or quote.get('email') or '')}", styles["Normal"]))
        story.append(Paragraph(f"Entrega: {escape(quote.get('delivery_date') or 'Sin fecha')} · Estado: {escape(quote.get('status', ''))}", styles["Normal"]))
        story.append(Spacer(1, 6 * mm))

        rows = [["Concepto", "Cantidad", "Precio", "Total"]]
        for line in quote.get("lines", []):
            total = line_total(line)
            rows.append([
                escape(str(line.get("description", ""))),
                f"{int(line.get('quantity', 0))}",
                f"{float(line.get('unit_price', 0)):.2f} {CURRENCY}",
                f"{total:.2f} {CURRENCY}",
            ])
        rows.extend(
            [
                ["", "", "Subtotal", f"{float(quote.get('subtotal', 0)):.2f} {CURRENCY}"],
                ["", "", "IVA", f"{float(quote.get('tax_amount', 0)):.2f} {CURRENCY}"],
                ["", "", "Total", f"{float(quote.get('total', 0)):.2f} {CURRENCY}"],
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
        if quote.get("notes"):
            story.append(Spacer(1, 8 * mm))
            story.append(Paragraph("<b>Notas y condiciones</b>", styles["Heading2"]))
            story.append(Paragraph(escape(str(quote["notes"])), styles["Normal"]))
    document.build(story)
    return buffer.getvalue()


def render_quotes_excel(quotes: list[dict[str, Any]]) -> bytes:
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
                quote.get("number", ""),
                quote.get("title", ""),
                quote.get("client_name", ""),
                quote.get("company", ""),
                quote.get("status", ""),
                quote.get("delivery_date", ""),
                quote.get("subtotal", 0),
                quote.get("tax_amount", 0),
                quote.get("total", 0),
            ]
        )

    lines = workbook.create_sheet("Conceptos")
    lines.append(["Presupuesto", "Concepto", "Cantidad", "Precio", "Total"])
    for cell in lines[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1f6f64")
    for quote in quotes:
        for line in quote.get("lines", []):
            lines.append([
                quote.get("number", ""),
                line.get("description", ""),
                int(line.get("quantity", 0)),
                line.get("unit_price", 0),
                line_total(line),
            ])

    clients = workbook.create_sheet("Clientes")
    clients.append(["Cliente", "Empresa", "Email", "Telefono", "Presupuesto", "Total"])
    for cell in clients[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="3f66a3")
    for quote in quotes:
        clients.append([
            quote.get("client_name", ""),
            quote.get("company", ""),
            quote.get("email", ""),
            quote.get("phone", ""),
            quote.get("number", ""),
            quote.get("total", 0),
        ])

    for sheet in workbook.worksheets:
        for column in sheet.columns:
            width = max(len(str(cell.value or "")) for cell in column)
            sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 12), 42)

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def export_filename(prefix: str, suffix: str, fallback: str = "presupuestos") -> str:
    safe = prefix.strip() or fallback
    return f"{safe}.{suffix}"


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "index.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "currency": CURRENCY}


@app.get("/api/settings")
def settings() -> dict[str, Any]:
    return {"currency": CURRENCY, "tax_rate": DEFAULT_TAX_RATE, "company": COMPANY}


@app.post("/api/quotes/pdf")
def quotes_pdf(payload: QuotesPayloadIn) -> Response:
    quotes = [as_dict(quote) for quote in payload.quotes]
    if not quotes:
        raise HTTPException(status_code=404, detail="No hay presupuestos para exportar")
    return Response(
        render_quotes_pdf(quotes),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="presupuestos-filtrados.pdf"'},
    )


@app.post("/api/quotes/excel")
def quotes_excel(payload: QuotesPayloadIn) -> Response:
    quotes = [as_dict(quote) for quote in payload.quotes]
    if not quotes:
        raise HTTPException(status_code=404, detail="No hay presupuestos para exportar")
    return Response(
        render_quotes_excel(quotes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="presupuestos-filtrados.xlsx"'},
    )


@app.post("/api/quotes/{quote_id:int}/pdf")
def quote_pdf(quote_id: int, payload: QuoteSnapshotIn) -> Response:
    quote = as_dict(payload)
    number = quote.get("number") or quote_number(quote_id)
    return Response(
        render_quotes_pdf([quote]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{number}.pdf"'},
    )


@app.post("/api/quotes/{quote_id:int}/excel")
def quote_excel(quote_id: int, payload: QuoteSnapshotIn) -> Response:
    quote = as_dict(payload)
    number = quote.get("number") or quote_number(quote_id)
    return Response(
        render_quotes_excel([quote]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{number}.xlsx"'},
    )


@app.post("/api/ai/analyze")
def ai_analyze(payload: AiAnalyzeIn) -> dict[str, str]:
    quotes = [as_dict(quote) for quote in payload.quotes]
    context = quote_context(quotes)
    total = sum(float(quote.get("total", 0)) for quote in quotes)
    accepted = sum(1 for quote in quotes if quote.get("status") == "accepted")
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
def ai_analyze_stream(payload: AiAnalyzeIn) -> StreamingResponse:
    quotes = [as_dict(quote) for quote in payload.quotes]
    context = quote_context(quotes)
    total = sum(float(quote.get("total", 0)) for quote in quotes)
    accepted = sum(1 for quote in quotes if quote.get("status") == "accepted")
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
    quotes = [as_dict(quote) for quote in payload.quotes]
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
    context, client_name = quote_payload_context(payload)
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
def ai_quote_summary(quote_id: int, payload: QuoteSnapshotIn) -> dict[str, str]:
    quote = as_dict(payload)
    fallback = (
        f"{quote.get('number', f'Q-{quote_id}')} resume una propuesta para {quote.get('client_name', '')} por {float(quote.get('total', 0)):.2f} {CURRENCY}, "
        f"con entrega prevista el {quote.get('delivery_date') or 'sin fecha cerrada'}."
    )
    prompt = (
        "Resume este presupuesto en espanol para que un cliente lo entienda rapido. Usa 3 frases y destaca valor, importe y siguiente paso:\n\n"
        f"{quote_context([quote])}"
    )
    return {"text": ollama_generate(prompt, fallback)}


@app.post("/api/quotes/{quote_id:int}/ai-summary/stream")
def ai_quote_summary_stream(quote_id: int, payload: QuoteSnapshotIn) -> StreamingResponse:
    quote = as_dict(payload)
    fallback = (
        f"{quote.get('number', f'Q-{quote_id}')} resume una propuesta para {quote.get('client_name', '')} por {float(quote.get('total', 0)):.2f} {CURRENCY}, "
        f"con entrega prevista el {quote.get('delivery_date') or 'sin fecha cerrada'}."
    )
    prompt = (
        "Resume este presupuesto en espanol para que un cliente lo entienda rapido. Usa markdown breve, 3 frases, "
        "y destaca valor, importe y siguiente paso:\n\n"
        f"{quote_context([quote])}"
    )
    return StreamingResponse(ollama_stream(prompt, fallback), media_type="text/plain; charset=utf-8")


@app.post("/api/quotes/{quote_id:int}/ai-followup")
def ai_quote_followup(quote_id: int, payload: QuoteSnapshotIn) -> dict[str, str]:
    quote = as_dict(payload)
    fallback = (
        f"Hola {quote.get('client_name', '')}, te escribo para saber si has podido revisar el presupuesto {quote.get('number', f'Q-{quote_id}')}. "
        "Si te encaja, puedo resolver dudas y dejar cerrados los siguientes pasos."
    )
    prompt = (
        "Redacta un email breve de seguimiento en espanol para este presupuesto. Tono cercano, profesional y orientado a cierre:\n\n"
        f"{quote_context([quote])}"
    )
    return {"text": ollama_generate(prompt, fallback)}


@app.post("/api/quotes/{quote_id:int}/ai-followup/stream")
def ai_quote_followup_stream(quote_id: int, payload: QuoteSnapshotIn) -> StreamingResponse:
    quote = as_dict(payload)
    fallback = (
        f"Hola {quote.get('client_name', '')}, te escribo para saber si has podido revisar el presupuesto {quote.get('number', f'Q-{quote_id}')}. "
        "Si te encaja, puedo resolver dudas y dejar cerrados los siguientes pasos."
    )
    prompt = (
        "Redacta un email breve de seguimiento en espanol para este presupuesto. "
        "Tono cercano, profesional y orientado a cierre. Devuelve solo el email, sin explicaciones:\n\n"
        f"{quote_context([quote])}"
    )
    return StreamingResponse(ollama_stream(prompt, fallback), media_type="text/plain; charset=utf-8")
