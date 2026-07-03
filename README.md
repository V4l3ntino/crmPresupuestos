# Demo 2 - Presupuestos y CRM comercial

Mini CRM para crear presupuestos, calcular impuestos y seguir oportunidades comerciales. Sirve como demo para freelancers que quieran vender automatizaciones internas a negocios pequeños.

## Funcionalidades

### Gestión comercial
- Registro de clientes con creación rápida desde el formulario.
- Catálogo de servicios/productos plantillables.
- Creación de presupuestos con líneas dinámicas, subtotal, IVA y total.
- Estados comerciales: borrador, enviado, aceptado y rechazado.
- Edición, duplicado y eliminación de presupuestos.
- Búsqueda por texto libre y filtro por estado.
- Fecha de entrega por presupuesto y cantidades enteras por concepto.
- Exportación PDF y Excel individual o por lote con datos fiscales de la empresa emisora.
- Persistencia local en el navegador con IndexedDB y botón de "Restablecer demo".

### Panel de control
- Resumen de pipeline con totales, aceptados y pendientes.
- Facturación potencial y facturación aceptada.
- Gráfico de barras del pipeline comercial.
- **Gráficos interactivos** (Chart.js): barras por estado, dona por facturación y línea de importes por presupuesto.

### Inteligencia artificial local (Ollama)
- Chat lateral con IA (Llama 3.1) con markdown renderizado (incluye tablas).
- Análisis de presupuestos filtrados con streaming.
- Resumen individual de cada presupuesto.
- Resumen del borrador actual directamente en el campo de notas del formulario.
- Generación de email de seguimiento comercial.
- Botón **Stop** para cancelar la respuesta de la IA en curso.
- Cancelación automática de peticiones al cerrar diálogos o recargar la página.
- Bloqueo de controles durante la generación para evitar interferencias.

### UX
- Modal de detalle con fechas comerciales (creado, enviado, aceptado).
- Editor con sticky submit y botón "Resumir con IA".
- Panel lateral de chat con apertura mediante botón flotante.
- Botones de editar/eliminar agrupados y diferenciados visualmente con iconos SVG.

## Stack

- Backend: FastAPI
- Base de datos: IndexedDB en el navegador
- Frontend: HTML, CSS y JavaScript vanilla
- Gráficos: Chart.js vía CDN
- IA local: Ollama (llama3.1:8b)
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
5. Ten en cuenta que los datos viven en el navegador del usuario, no en el servidor.

## Endpoints principales

### Clientes
- `GET /api/clients`
- `POST /api/clients`

### Plantillas
- `GET /api/items`
- `POST /api/items`
- `DELETE /api/items/{item_id}`

### Presupuestos
- Exportación PDF y Excel vía `POST` enviando el presupuesto o la selección filtrada al backend.

### IA (Ollama)
- `POST /api/ai/analyze` — análisis síncrono del pipeline
- `POST /api/ai/analyze/stream` — análisis con streaming
- `POST /api/ai/chat` — chat libre con contexto de presupuestos
- `POST /api/ai/quote-draft-summary/stream` — resumen del borrador en texto plano
- `POST /api/quotes/{quote_id}/ai-summary` — resumen síncrono de un presupuesto
- `POST /api/quotes/{quote_id}/ai-summary/stream` — resumen con streaming
- `POST /api/quotes/{quote_id}/ai-followup` — email de seguimiento síncrono
- `POST /api/quotes/{quote_id}/ai-followup/stream` — email de seguimiento con streaming

### Estado / configuración
- `GET /api/health`
- `GET /api/settings`
