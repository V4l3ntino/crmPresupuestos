import json
import logging
import os
import re
import threading
from datetime import datetime
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Any, Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from pydantic import BaseModel, EmailStr, Field
from transformers import AutoTokenizer
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DEFAULT_TAX_RATE = float(os.getenv("DEFAULT_TAX_RATE", "21"))
CURRENCY = os.getenv("CURRENCY", "EUR")
DEEPINFRA_API_URL = os.getenv("DEEPINFRA_API_URL", "https://api.deepinfra.com/v1/openai/chat/completions")
DEEPINFRA_API_KEY = os.getenv("DEEPINFRA_API_KEY", "")
DEEPINFRA_MODEL = os.getenv("DEEPINFRA_MODEL", "meta-llama/Meta-Llama-3.1-8B-Instruct-Turbo")
LLAMA_TOKENIZER_MODEL = os.getenv("LLAMA_TOKENIZER_MODEL", "meta-llama/Meta-Llama-3.1-8B-Instruct")
DEEPINFRA_TIMEOUT = int(os.getenv("DEEPINFRA_TIMEOUT", "120"))
AI_SPEND_LIMIT_EUR = float(os.getenv("AI_SPEND_LIMIT_EUR", "2"))
DEEPINFRA_INPUT_PRICE_PER_1M = float(os.getenv("DEEPINFRA_INPUT_PRICE_PER_1M", "0.02"))
DEEPINFRA_OUTPUT_PRICE_PER_1M = float(os.getenv("DEEPINFRA_OUTPUT_PRICE_PER_1M", "0.03"))
DEEPINFRA_MAX_COMPLETION_TOKENS = int(os.getenv("DEEPINFRA_MAX_COMPLETION_TOKENS", "1024"))
HUGGINGFACE_HUB_TOKEN = os.getenv("HUGGINGFACE_HUB_TOKEN", "") or os.getenv("HF_TOKEN", "")
COMPANY = {
    "name": os.getenv("COMPANY_NAME", "Nova Digital Studio"),
    "tax_id": os.getenv("COMPANY_TAX_ID", "B00000000"),
    "email": os.getenv("COMPANY_EMAIL", "hola@example.com"),
    "phone": os.getenv("COMPANY_PHONE", "+34 600 000 000"),
    "address": os.getenv("COMPANY_ADDRESS", "Calle Demo 1, Madrid"),
}

logger = logging.getLogger(__name__)
TOKENIZER_LOCK = threading.Lock()
ACCOUNTING_LOCK = threading.Lock()
TOKENIZER: AutoTokenizer | None = None
TOKENIZER_IS_APPROXIMATE = False
AI_ACCOUNTING = {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "estimated_cost_eur": 0.0,
    "reserved_cost_eur": 0.0,
}


class ApproxTokenizer:
    def apply_chat_template(self, messages: list[dict[str, str]], tokenize: bool = False, add_generation_prompt: bool = False) -> list[int] | str:
        rendered = []
        for message in messages:
            rendered.append(f"{message['role']}: {message['content']}")
        if add_generation_prompt:
            rendered.append("assistant:")
        text = "\n".join(rendered)
        return self.encode(text) if tokenize else text

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        parts = re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE)
        tokens = [abs(hash(part)) % 2_000_000_000 for part in parts]
        if add_special_tokens and tokens:
            return [1, *tokens, 2]
        return tokens or [0]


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
    payload = {
        "currency": CURRENCY,
        "metrics": {
            "count": len(quotes),
            "accepted": sum(1 for quote in quotes if quote.get("status") == "accepted"),
            "total": round(sum(float(quote.get("total", 0)) for quote in quotes), 2),
        },
        "quotes": [
            {
                "accepted_at": quote.get("accepted_at", ""),
                "client_name": quote.get("client_name", ""),
                "company": quote.get("company", ""),
                "created_at": quote.get("created_at", ""),
                "delivery_date": quote.get("delivery_date", ""),
                "email": quote.get("email", ""),
                "id": quote.get("id", 0),
                "lines": [
                    {
                        "description": line.get("description", ""),
                        "quantity": int(line.get("quantity", 0)),
                        "total": round(float(line_total(line)), 2),
                        "unit_price": round(float(line.get("unit_price", 0)), 2),
                    }
                    for line in quote.get("lines", [])
                ],
                "notes": quote.get("notes", ""),
                "number": quote.get("number", ""),
                "phone": quote.get("phone", ""),
                "rejected_at": quote.get("rejected_at", ""),
                "sent_at": quote.get("sent_at", ""),
                "status": quote.get("status", ""),
                "subtotal": round(float(quote.get("subtotal", 0)), 2),
                "tax_amount": round(float(quote.get("tax_amount", 0)), 2),
                "tax_rate": round(float(quote.get("tax_rate", DEFAULT_TAX_RATE)), 2),
                "title": quote.get("title", ""),
                "total": round(float(quote.get("total", 0)), 2),
                "updated_at": quote.get("updated_at", ""),
                "valid_days": int(quote.get("valid_days", 15)),
            }
            for quote in quotes
        ],
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def quote_payload_context(payload: QuoteIn) -> tuple[str, str]:
    validate_delivery_date(payload.delivery_date)
    subtotal = round(sum(line.quantity * line.unit_price for line in payload.lines), 2)
    tax_amount = round(subtotal * payload.tax_rate / 100, 2)
    total = round(subtotal + tax_amount, 2)
    context = {
        "currency": CURRENCY,
        "draft": {
            "client_id": payload.client_id,
            "delivery_date": payload.delivery_date,
            "lines": [
                {
                    "description": line.description,
                    "quantity": line.quantity,
                    "total": round(line.quantity * line.unit_price, 2),
                    "unit_price": round(line.unit_price, 2),
                }
                for line in payload.lines
            ],
            "notes": payload.notes or "",
            "subtotal": subtotal,
            "tax_amount": tax_amount,
            "tax_rate": round(payload.tax_rate, 2),
            "title": payload.title,
            "total": total,
        },
    }
    return json.dumps(context, ensure_ascii=False, separators=(",", ":"), sort_keys=True), f"Cliente {payload.client_id}"


def build_messages(system_prompt: str, user_content: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]


def get_tokenizer() -> AutoTokenizer:
    global TOKENIZER, TOKENIZER_IS_APPROXIMATE
    with TOKENIZER_LOCK:
        if TOKENIZER is None:
            try:
                TOKENIZER = AutoTokenizer.from_pretrained(
                    LLAMA_TOKENIZER_MODEL,
                    use_fast=True,
                    token=HUGGINGFACE_HUB_TOKEN or None,
                )
                logger.info("Loaded exact Llama 3.1 tokenizer from Hugging Face")
            except Exception as exc:
                TOKENIZER = ApproxTokenizer()  # type: ignore[assignment]
                TOKENIZER_IS_APPROXIMATE = True
                logger.warning(
                    "Falling back to approximate tokenizer because the exact Llama 3.1 tokenizer could not be loaded: %s",
                    exc,
                )
        return TOKENIZER


def estimate_prompt_tokens(messages: list[dict[str, str]]) -> int:
    tokenizer = get_tokenizer()
    try:
        encoded = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
        return len(encoded)
    except Exception:
        rendered = "".join(f"{message['role']}: {message['content']}\n" for message in messages)
        return len(tokenizer.encode(rendered, add_special_tokens=True))


def estimate_completion_tokens(text: str) -> int:
    tokenizer = get_tokenizer()
    cleaned = text.replace("</s>", "")
    return len(tokenizer.encode(cleaned, add_special_tokens=False))


def tokens_to_cost_eur(prompt_tokens: int, completion_tokens: int) -> float:
    return (prompt_tokens * DEEPINFRA_INPUT_PRICE_PER_1M + completion_tokens * DEEPINFRA_OUTPUT_PRICE_PER_1M) / 1_000_000


def accounting_snapshot() -> dict[str, float | int]:
    with ACCOUNTING_LOCK:
        return dict(AI_ACCOUNTING)


def reserve_budget(prompt_tokens: int) -> tuple[int, float]:
    prompt_cost = tokens_to_cost_eur(prompt_tokens, 0)
    with ACCOUNTING_LOCK:
        spent = AI_ACCOUNTING["estimated_cost_eur"]
        reserved = AI_ACCOUNTING["reserved_cost_eur"]
        available = AI_SPEND_LIMIT_EUR - spent - reserved
        if available <= prompt_cost:
            raise HTTPException(status_code=402, detail="Se alcanzó el límite de 2 EUR para IA")
        remaining_after_prompt = available - prompt_cost
        max_completion_tokens = int((remaining_after_prompt * 1_000_000) / DEEPINFRA_OUTPUT_PRICE_PER_1M)
        if max_completion_tokens <= 0:
            raise HTTPException(status_code=402, detail="Se alcanzó el límite de 2 EUR para IA")
        max_completion_tokens = min(DEEPINFRA_MAX_COMPLETION_TOKENS, max_completion_tokens)
        reserved_cost = prompt_cost + tokens_to_cost_eur(0, max_completion_tokens)
        if reserved_cost > available:
            max_completion_tokens = max(1, int(((available - prompt_cost) * 1_000_000) / DEEPINFRA_OUTPUT_PRICE_PER_1M))
            reserved_cost = prompt_cost + tokens_to_cost_eur(0, max_completion_tokens)
            if reserved_cost > available:
                raise HTTPException(status_code=402, detail="Se alcanzó el límite de 2 EUR para IA")
        AI_ACCOUNTING["reserved_cost_eur"] += reserved_cost
        return max_completion_tokens, reserved_cost


def finalize_usage(reserved_cost: float, prompt_tokens: int, completion_tokens: int) -> float:
    cost = tokens_to_cost_eur(prompt_tokens, completion_tokens)
    with ACCOUNTING_LOCK:
        AI_ACCOUNTING["reserved_cost_eur"] = max(0.0, AI_ACCOUNTING["reserved_cost_eur"] - reserved_cost)
        AI_ACCOUNTING["prompt_tokens"] += prompt_tokens
        AI_ACCOUNTING["completion_tokens"] += completion_tokens
        AI_ACCOUNTING["estimated_cost_eur"] += cost
        logger.info(
            "AI usage prompt_tokens=%s completion_tokens=%s cost_eur=%.6f total_cost_eur=%.6f",
            prompt_tokens,
            completion_tokens,
            cost,
            AI_ACCOUNTING["estimated_cost_eur"],
        )
        return AI_ACCOUNTING["estimated_cost_eur"]


def release_reservation(reserved_cost: float) -> None:
    if reserved_cost <= 0:
        return
    with ACCOUNTING_LOCK:
        AI_ACCOUNTING["reserved_cost_eur"] = max(0.0, AI_ACCOUNTING["reserved_cost_eur"] - reserved_cost)


def ensure_deepinfra_key() -> None:
    if not DEEPINFRA_API_KEY:
        raise HTTPException(status_code=500, detail="Falta configurar DEEPINFRA_API_KEY en el backend")


def http_error_detail(exc: HTTPError) -> str:
    body = exc.read().decode(errors="ignore")
    if body:
        try:
            payload = json.loads(body)
            if isinstance(payload, dict):
                if isinstance(payload.get("error"), dict):
                    return str(payload["error"].get("message") or payload["error"].get("type") or body)
                return str(payload.get("detail") or payload.get("message") or body)
        except json.JSONDecodeError:
            return body
    return exc.reason if isinstance(exc.reason, str) else f"HTTP {exc.code}"


ANALYZE_PROMPT = (
    "Eres consultor comercial senior dentro de un CRM de presupuestos.\n"
    "Analiza SOLO el contenido del bloque CONTEXTO. No inventes datos.\n"
    "Responde en español.\n"
    "Responde de forma breve, directa y al grano.\n"
    "No escribas introducciones largas ni recomendaciones genéricas.\n"
    "Si falta un dato, di 'no consta'.\n"
    "Devuelve exactamente estas secciones y en este orden: Resumen rapido, Presupuestos prioritarios, Riesgos, Siguiente accion.\n"
    "En cada sección usa 1 a 3 bullets máximo.\n"
    "En prioridades, ordena por probabilidad de cierre, estado, importe, antiguedad y fecha de entrega.\n"
    "Usa bullets accionables y tono directo.\n"
    "CONTEXTO:\n"
)

ANALYZE_STREAM_PROMPT = (
    "Eres consultor comercial senior dentro de un CRM de presupuestos.\n"
    "Analiza SOLO el contenido del bloque CONTEXTO. No inventes datos.\n"
    "Responde en español.\n"
    "Responde de forma breve, directa y al grano.\n"
    "No escribas introducciones largas ni recomendaciones genéricas.\n"
    "Si falta un dato, di 'no consta'.\n"
    "Devuelve markdown con exactamente estas secciones y en este orden: ## Resumen rapido, ## Presupuestos prioritarios, ## Riesgos, ## Siguiente accion.\n"
    "En cada sección usa 1 a 3 bullets máximo.\n"
    "En prioridades, ordena por probabilidad de cierre, estado, importe, antiguedad y fecha de entrega.\n"
    "Usa bullets accionables y tono directo.\n"
    "CONTEXTO:\n"
)

CHAT_PROMPT = (
    "Eres el asistente comercial integrado en un CRM de presupuestos.\n"
    "Responde en español y en markdown limpio.\n"
    "Responde de forma breve, directa y al grano.\n"
    "No des explicaciones largas ni relleno.\n"
    "Usa solo el contenido del bloque CONTEXTO como base factual. No inventes datos.\n"
    "Da recomendaciones prácticas y orientadas a venta.\n"
    "CONTEXTO:\n"
)

DRAFT_SUMMARY_PROMPT = (
    "Redacta un RESUMEN DEL PRESUPUESTO en español para pegarlo en el campo de notas.\n"
    "No escribas un email, no saludes al cliente y no uses despedidas.\n"
    "No incluyas encabezados de ningún tipo. No uses markdown, asteriscos, guiones ni numeros con punto.\n"
    "Escribe en 2 o 3 parrafos naturales y fluidos, breves y al grano.\n"
    "Incluye qué incluye la propuesta, el importe total y el plazo de entrega.\n"
    "El tono debe ser de resumen comercial interno, no de correo.\n"
    "CONTEXTO:\n"
)

SUMMARY_PROMPT = (
    "Resume este presupuesto en espanol para que un cliente lo entienda rapido.\n"
    "Usa 2 o 3 frases, ve al grano y destaca valor, importe y siguiente paso.\n"
    "CONTEXTO:\n"
)

FOLLOWUP_PROMPT = (
    "Redacta un email breve de seguimiento en espanol para este presupuesto.\n"
    "Tono cercano, profesional y orientado a cierre. Devuelve solo el email, corto y sin explicaciones.\n"
    "CONTEXTO:\n"
)


def deepinfra_generate(messages: list[dict[str, str]], fallback: str, max_tokens: int | None = None) -> str:
    ensure_deepinfra_key()
    prompt_tokens = estimate_prompt_tokens(messages)
    reserved_cost = 0.0
    max_tokens_to_send = max_tokens
    if max_tokens is None:
        max_tokens_to_send, reserved_cost = reserve_budget(prompt_tokens)
    data = json.dumps(
        {"model": DEEPINFRA_MODEL, "stream": False, "messages": messages, "max_tokens": max_tokens_to_send},
        ensure_ascii=False,
    ).encode()
    headers = {"Content-Type": "application/json"}
    if DEEPINFRA_API_KEY:
        headers["Authorization"] = f"Bearer {DEEPINFRA_API_KEY}"
    request = Request(DEEPINFRA_API_URL, data=data, headers=headers, method="POST")
    try:
        with urlopen(request, timeout=DEEPINFRA_TIMEOUT) as response:
            payload = json.loads(response.read().decode())
            choices = payload.get("choices") or []
            if choices:
                message = choices[0].get("message") or {}
                content = (message.get("content") or fallback).strip()
                if not reserved_cost:
                    max_tokens_to_send, reserved_cost = reserve_budget(prompt_tokens)
                finalize_usage(reserved_cost, prompt_tokens, estimate_completion_tokens(content))
                return content
            if not reserved_cost:
                max_tokens_to_send, reserved_cost = reserve_budget(prompt_tokens)
            finalize_usage(reserved_cost, prompt_tokens, 0)
            return fallback
    except HTTPError as exc:
        release_reservation(reserved_cost)
        raise HTTPException(status_code=502, detail=http_error_detail(exc)) from exc
    except (OSError, URLError, TimeoutError, json.JSONDecodeError, KeyError, IndexError) as exc:
        release_reservation(reserved_cost)
        raise HTTPException(status_code=502, detail="Error al consultar DeepInfra") from exc


def deepinfra_stream(messages: list[dict[str, str]], fallback: str, max_tokens: int | None = None) -> Any:
    ensure_deepinfra_key()
    prompt_tokens = estimate_prompt_tokens(messages)
    reserved_cost = 0.0
    max_tokens_to_send = max_tokens
    if max_tokens is None:
        max_tokens_to_send, reserved_cost = reserve_budget(prompt_tokens)

    def iterator() -> Any:
        nonlocal reserved_cost
        data = json.dumps(
            {"model": DEEPINFRA_MODEL, "stream": True, "messages": messages, "max_tokens": max_tokens_to_send},
            ensure_ascii=False,
        ).encode()
        headers = {"Content-Type": "application/json"}
        if DEEPINFRA_API_KEY:
            headers["Authorization"] = f"Bearer {DEEPINFRA_API_KEY}"
        request = Request(DEEPINFRA_API_URL, data=data, headers=headers, method="POST")
        emitted = False
        request_ok = False
        completion_parts: list[str] = []
        try:
            with urlopen(request, timeout=DEEPINFRA_TIMEOUT) as response:
                request_ok = True
                for line in response:
                    if not line.strip():
                        continue
                    decoded = line.decode().strip()
                    if decoded.startswith("data: "):
                        decoded = decoded[6:].strip()
                    if not decoded or decoded == "[DONE]":
                        if decoded == "[DONE]":
                            break
                        continue
                    payload = json.loads(decoded)
                    choices = payload.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    chunk = delta.get("content", "")
                    if chunk:
                        if chunk == "</s>":
                            continue
                        emitted = True
                        completion_parts.append(chunk)
                        yield chunk
                    finish_reason = choices[0].get("finish_reason")
                    if finish_reason:
                        break
        except HTTPError as exc:
            if not emitted:
                yield f"Error al consultar DeepInfra: {http_error_detail(exc)}"
        except (OSError, URLError, TimeoutError, json.JSONDecodeError, KeyError, IndexError):
            if not emitted:
                yield "Error al consultar DeepInfra"
        finally:
            if request_ok:
                if not reserved_cost:
                    _, reserved_cost = reserve_budget(prompt_tokens)
                finalize_usage(reserved_cost, prompt_tokens, estimate_completion_tokens("".join(completion_parts)))
            else:
                release_reservation(reserved_cost)

    return iterator()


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
    fallback = (
        "Analisis local: revisa el resumen de presupuestos visibles y prioriza oportunidades enviadas, fechas de entrega y riesgos comerciales."
    )
    messages = build_messages(ANALYZE_PROMPT, context or "{}")
    return {"text": deepinfra_generate(messages, fallback)}


@app.post("/api/ai/analyze/stream")
def ai_analyze_stream(payload: AiAnalyzeIn) -> StreamingResponse:
    quotes = [as_dict(quote) for quote in payload.quotes]
    context = quote_context(quotes)
    fallback = (
        "Analisis local: revisa el resumen de presupuestos visibles y prioriza oportunidades enviadas, fechas de entrega y riesgos comerciales."
    )
    messages = build_messages(ANALYZE_STREAM_PROMPT, context or "{}")
    return StreamingResponse(deepinfra_stream(messages, fallback), media_type="text/plain; charset=utf-8")


@app.post("/api/ai/chat")
def ai_chat(payload: AiChatIn) -> StreamingResponse:
    quotes = [as_dict(quote) for quote in payload.quotes]
    context = quote_context(quotes)
    fallback = "No he podido generar una respuesta con la IA en la nube ahora mismo. Revisa la clave y la conectividad."
    messages = build_messages(CHAT_PROMPT, f"{context or '{}'}\n\nPregunta del usuario: {payload.message}")
    return StreamingResponse(deepinfra_stream(messages, fallback), media_type="text/plain; charset=utf-8")


@app.post("/api/ai/quote-draft-summary/stream")
def ai_quote_draft_summary_stream(payload: QuoteIn) -> StreamingResponse:
    context, client_name = quote_payload_context(payload)
    fallback = f"Resumen del presupuesto para {client_name}: propuesta por revisar con entrega prevista el {payload.delivery_date}."
    messages = build_messages(DRAFT_SUMMARY_PROMPT, context)
    return StreamingResponse(deepinfra_stream(messages, fallback), media_type="text/plain; charset=utf-8")


@app.post("/api/quotes/{quote_id:int}/ai-summary")
def ai_quote_summary(quote_id: int, payload: QuoteSnapshotIn) -> dict[str, str]:
    quote = as_dict(payload)
    fallback = (
        f"{quote.get('number', f'Q-{quote_id}')} resume una propuesta para {quote.get('client_name', '')} por {float(quote.get('total', 0)):.2f} {CURRENCY}, "
        f"con entrega prevista el {quote.get('delivery_date') or 'sin fecha cerrada'}."
    )
    messages = build_messages(SUMMARY_PROMPT, quote_context([quote]))
    return {"text": deepinfra_generate(messages, fallback)}


@app.post("/api/quotes/{quote_id:int}/ai-summary/stream")
def ai_quote_summary_stream(quote_id: int, payload: QuoteSnapshotIn) -> StreamingResponse:
    quote = as_dict(payload)
    fallback = (
        f"{quote.get('number', f'Q-{quote_id}')} resume una propuesta para {quote.get('client_name', '')} por {float(quote.get('total', 0)):.2f} {CURRENCY}, "
        f"con entrega prevista el {quote.get('delivery_date') or 'sin fecha cerrada'}."
    )
    messages = build_messages(SUMMARY_PROMPT, quote_context([quote]))
    return StreamingResponse(deepinfra_stream(messages, fallback), media_type="text/plain; charset=utf-8")


@app.post("/api/quotes/{quote_id:int}/ai-followup")
def ai_quote_followup(quote_id: int, payload: QuoteSnapshotIn) -> dict[str, str]:
    quote = as_dict(payload)
    fallback = (
        f"Hola {quote.get('client_name', '')}, te escribo para saber si has podido revisar el presupuesto {quote.get('number', f'Q-{quote_id}')}. "
        "Si te encaja, puedo resolver dudas y dejar cerrados los siguientes pasos."
    )
    messages = build_messages(FOLLOWUP_PROMPT, quote_context([quote]))
    return {"text": deepinfra_generate(messages, fallback)}


@app.post("/api/quotes/{quote_id:int}/ai-followup/stream")
def ai_quote_followup_stream(quote_id: int, payload: QuoteSnapshotIn) -> StreamingResponse:
    quote = as_dict(payload)
    fallback = (
        f"Hola {quote.get('client_name', '')}, te escribo para saber si has podido revisar el presupuesto {quote.get('number', f'Q-{quote_id}')}. "
        "Si te encaja, puedo resolver dudas y dejar cerrados los siguientes pasos."
    )
    messages = build_messages(FOLLOWUP_PROMPT, quote_context([quote]))
    return StreamingResponse(deepinfra_stream(messages, fallback), media_type="text/plain; charset=utf-8")
