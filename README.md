# Demo 2 - Presupuestos y CRM comercial

Mini CRM para crear presupuestos, calcular impuestos y seguir oportunidades comerciales. Sirve como demo para freelancers que quieran vender automatizaciones internas a negocios pequeños.

## Funcionalidades

- Registro de clientes.
- Catálogo de servicios/productos.
- Creación de presupuestos con líneas, subtotal, IVA y total.
- Estados comerciales: borrador, enviado, aceptado y rechazado.
- Resumen de pipeline, facturación potencial y facturación aceptada.
- Búsqueda y filtro por estado.
- Edición, duplicado y eliminación de presupuestos.
- Modal de detalle con fechas comerciales.
- Plantillas rápidas de servicios.
- PDF y Excel individual o por lote desde backend con datos fiscales de la empresa emisora.
- Chat lateral con IA local mediante Ollama, markdown renderizado, análisis de pipeline, resumen y email de seguimiento con streaming.
- Fecha de entrega en cada presupuesto y cantidades enteras por concepto.
- SQLite, variables de entorno y Docker Compose.

## Stack

- Backend: FastAPI
- Base de datos: SQLite
- Frontend: HTML, CSS y JavaScript
- Despliegue: Docker / Docker Compose

## Ejecutar en local sin Docker

```bash
cd ~/Escritorio/Demo_2
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8012
```

Abre `http://localhost:8012`.

## Ejecutar con Docker

```bash
cd ~/Escritorio/Demo_2
cp .env.example .env
docker compose up --build
```

## Producción en VPS

1. Copiar el proyecto a la VPS.
2. Crear `.env` desde `.env.example`.
3. Ejecutar `docker compose up -d --build`.
4. Publicar detrás de Nginx/Caddy con HTTPS.
5. Programar backup del volumen `demo2_data`.

## Endpoints principales

- `GET /api/health`
- `GET /api/clients`
- `POST /api/clients`
- `GET /api/items`
- `GET /api/quotes`
- `GET /api/quotes/{quote_id}`
- `POST /api/quotes`
- `PUT /api/quotes/{quote_id}`
- `PATCH /api/quotes/{quote_id}/status`
- `GET /api/quotes/{quote_id}/pdf`
- `GET /api/quotes/{quote_id}/excel`
- `GET /api/quotes/pdf`
- `GET /api/quotes/excel`
- `POST /api/ai/analyze`
- `POST /api/ai/analyze/stream`
- `POST /api/ai/chat`
- `POST /api/ai/quote-draft-summary/stream`
- `POST /api/quotes/{quote_id}/ai-summary`
- `POST /api/quotes/{quote_id}/ai-summary/stream`
- `POST /api/quotes/{quote_id}/ai-followup`
- `POST /api/quotes/{quote_id}/ai-followup/stream`
- `DELETE /api/quotes/{quote_id}`
