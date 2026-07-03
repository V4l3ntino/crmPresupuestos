const clientForm = document.querySelector("#clientForm");
const quoteForm = document.querySelector("#quoteForm");
const clientSelect = document.querySelector("#clientSelect");
const quotesEl = document.querySelector("#quotes");
const linesEl = document.querySelector("#lines");
const message = document.querySelector("#message");
const summaryEl = document.querySelector("#summary");
const pipelineHint = document.querySelector("#pipelineHint");
const submitQuote = document.querySelector("#submitQuote");
const cancelEdit = document.querySelector("#cancelEdit");
const summarizeDraftButton = document.querySelector("#summarizeDraftButton");
const searchInput = document.querySelector("#searchInput");
const statusFilter = document.querySelector("#statusFilter");
const pipelineChart = document.querySelector("#pipelineChart");
const companyBox = document.querySelector("#companyBox");
const quoteDialog = document.querySelector("#quoteDialog");
const quoteDetail = document.querySelector("#quoteDetail");
const closeModal = document.querySelector("#closeModal");
const newQuoteButton = document.querySelector("#newQuoteButton");
const quoteEditorDialog = document.querySelector("#quoteEditorDialog");
const closeEditor = document.querySelector("#closeEditor");
const editorEyebrow = document.querySelector("#editorEyebrow");
const editorTitle = document.querySelector("#editorTitle");
const saveClientButton = document.querySelector("#saveClientButton");
const openTemplates = document.querySelector("#openTemplates");
const templateDialog = document.querySelector("#templateDialog");
const closeTemplates = document.querySelector("#closeTemplates");
const templateSearch = document.querySelector("#templateSearch");
const templateList = document.querySelector("#templateList");
const toggleTemplateForm = document.querySelector("#toggleTemplateForm");
const templateForm = document.querySelector("#templateForm");
const cancelTemplateForm = document.querySelector("#cancelTemplateForm");
const aiAnalyzeButton = document.querySelector("#aiAnalyzeButton");
const exportPdfButton = document.querySelector("#exportPdfButton");
const exportExcelButton = document.querySelector("#exportExcelButton");
const aiDrawer = document.querySelector("#aiDrawer");
const aiDrawerMessages = document.querySelector("#aiDrawerMessages");
const closeAiDrawer = document.querySelector("#closeAiDrawer");
const aiChatForm = document.querySelector("#aiChatForm");
const aiChatInput = document.querySelector("#aiChatInput");
const emailDialog = document.querySelector("#emailDialog");
const emailDialogTitle = document.querySelector("#emailDialogTitle");
const emailState = document.querySelector("#emailState");
const emailOutput = document.querySelector("#emailOutput");
const closeEmailDialog = document.querySelector("#closeEmailDialog");
const copyEmailButton = document.querySelector("#copyEmailButton");

let currentQuotes = [];
let currentItems = [];
let currentClients = [];
let currentSettings = { currency: "EUR", company: {} };

const DEMO_DB_NAME = "demo2-local";
const DEMO_DB_VERSION = 1;

function roundMoney(value) {
  return Math.round(Number(value || 0) * 100) / 100;
}

function daysFromNow(days) {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return date;
}

function isoDateTime(days = 0) {
  return daysFromNow(days).toISOString();
}

function isoDate(days = 0) {
  return daysFromNow(days).toISOString().slice(0, 10);
}

function computeLineTotal(quantity, unitPrice) {
  return roundMoney((Number(quantity) || 0) * (Number(unitPrice) || 0));
}

function computeQuoteTotals(lines, taxRate) {
  const subtotal = roundMoney(lines.reduce((sum, line) => sum + computeLineTotal(line.quantity, line.unit_price), 0));
  const taxAmount = roundMoney(subtotal * (Number(taxRate) || 0) / 100);
  return { subtotal, taxAmount, total: roundMoney(subtotal + taxAmount) };
}

function createDemoSeed() {
  const year = new Date().getUTCFullYear();
  const clients = [
    { id: 1, name: "Cliente Demo", email: "cliente@example.com", company: "Negocio Local SL", phone: "+34 600 000 000", created_at: isoDateTime(-12) },
    { id: 2, name: "Clínica Salud Natural", email: "hola@saludnatural.es", company: "Salud Natural S.L.", phone: "+34 611 222 333", created_at: isoDateTime(-10) },
    { id: 3, name: "Taller Alba", email: "admin@talleralba.com", company: "Taller Alba CB", phone: "+34 622 333 444", created_at: isoDateTime(-9) },
  ];
  const items = [
    { id: 1, name: "Web corporativa", description: "Diseño e implementación de web profesional", unit_price: 950 },
    { id: 2, name: "Automatización interna", description: "Workflow para reducir tareas manuales", unit_price: 680 },
    { id: 3, name: "Mantenimiento mensual", description: "Soporte, mejoras y monitorización básica", unit_price: 180 },
    { id: 4, name: "CRM ligero", description: "Panel comercial para seguimiento de oportunidades", unit_price: 1240 },
  ];
  const quoteRows = [
    {
      client_id: 1,
      title: "Proyecto web y automatización",
      delivery_date: isoDate(14),
      tax_rate: 21,
      notes: "Incluye reunión inicial, entrega documentada y soporte de arranque.",
      status: "sent",
      created_at: isoDateTime(-11),
      updated_at: isoDateTime(-11),
      sent_at: isoDateTime(-9),
      accepted_at: "",
      rejected_at: "",
      lines: [
        { description: "Web corporativa", quantity: 1, unit_price: 950 },
        { description: "Automatización interna", quantity: 1, unit_price: 680 },
      ],
    },
    {
      client_id: 2,
      title: "Web clínica + seguimiento",
      delivery_date: isoDate(11),
      tax_rate: 21,
      notes: "Propuesta orientada a captación de nuevas citas y automatización de seguimiento.",
      status: "accepted",
      created_at: isoDateTime(-8),
      updated_at: isoDateTime(-7),
      sent_at: isoDateTime(-7),
      accepted_at: isoDateTime(-4),
      rejected_at: "",
      lines: [
        { description: "CRM ligero", quantity: 1, unit_price: 1240 },
        { description: "Mantenimiento mensual", quantity: 3, unit_price: 180 },
      ],
    },
    {
      client_id: 3,
      title: "Automatización de taller",
      delivery_date: isoDate(18),
      tax_rate: 21,
      notes: "Pendiente de validar alcance final con el equipo de operaciones.",
      status: "draft",
      created_at: isoDateTime(-5),
      updated_at: isoDateTime(-5),
      sent_at: "",
      accepted_at: "",
      rejected_at: "",
      lines: [
        { description: "Automatización interna", quantity: 1, unit_price: 680 },
        { description: "Mantenimiento mensual", quantity: 2, unit_price: 180 },
      ],
    },
    {
      client_id: 1,
      title: "Propuesta de soporte comercial",
      delivery_date: isoDate(20),
      tax_rate: 21,
      notes: "Revisar objeciones de precio antes de reenviar.",
      status: "rejected",
      created_at: isoDateTime(-15),
      updated_at: isoDateTime(-13),
      sent_at: isoDateTime(-13),
      accepted_at: "",
      rejected_at: isoDateTime(-2),
      lines: [
        { description: "Mantenimiento mensual", quantity: 6, unit_price: 180 },
      ],
    },
  ];

  const quotes = quoteRows.map((quote, index) => {
    const client = clients.find(item => item.id === quote.client_id) || {};
    const { subtotal, taxAmount, total } = computeQuoteTotals(quote.lines, quote.tax_rate);
    return {
      id: index + 1,
      number: `Q-${year}-${String(index + 1).padStart(4, "0")}`,
      client_id: quote.client_id,
      client_name: client.name || "",
      company: client.company || "",
      email: client.email || "",
      phone: client.phone || "",
      title: quote.title,
      valid_days: 15,
      delivery_date: quote.delivery_date,
      tax_rate: quote.tax_rate,
      subtotal,
      tax_amount: taxAmount,
      total,
      notes: quote.notes,
      status: quote.status,
      created_at: quote.created_at,
      updated_at: quote.updated_at,
      sent_at: quote.sent_at,
      accepted_at: quote.accepted_at,
      rejected_at: quote.rejected_at,
      lines: quote.lines.map(line => ({ ...line, total: computeLineTotal(line.quantity, line.unit_price) })),
    };
  });

  return {
    settings: {
      currency: "EUR",
      tax_rate: 21,
      company: {
        name: "Nova Digital Studio",
        tax_id: "B00000000",
        email: "hola@example.com",
        phone: "+34 600 000 000",
        address: "Calle Demo 1, Madrid",
      },
    },
    clients,
    items,
    quotes,
  };
}

const demoSeed = createDemoSeed();
let dbPromise = null;

function openDemoDb() {
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve, reject) => {
    const request = indexedDB.open(DEMO_DB_NAME, DEMO_DB_VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains("clients")) db.createObjectStore("clients", { keyPath: "id", autoIncrement: true });
      if (!db.objectStoreNames.contains("items")) db.createObjectStore("items", { keyPath: "id", autoIncrement: true });
      if (!db.objectStoreNames.contains("quotes")) db.createObjectStore("quotes", { keyPath: "id", autoIncrement: true });
    };
    request.onerror = () => reject(request.error);
    request.onsuccess = () => resolve(request.result);
  });
  return dbPromise;
}

async function idbReadAll(storeName) {
  const db = await openDemoDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readonly");
    const request = tx.objectStore(storeName).getAll();
    request.onsuccess = () => resolve(request.result || []);
    request.onerror = () => reject(request.error);
  });
}

async function idbGet(storeName, id) {
  const db = await openDemoDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readonly");
    const request = tx.objectStore(storeName).get(id);
    request.onsuccess = () => resolve(request.result || null);
    request.onerror = () => reject(request.error);
  });
}

async function idbPut(storeName, value) {
  const db = await openDemoDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readwrite");
    const request = tx.objectStore(storeName).put(value);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function idbAdd(storeName, value) {
  const db = await openDemoDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readwrite");
    const request = tx.objectStore(storeName).add(value);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function idbDelete(storeName, id) {
  const db = await openDemoDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readwrite");
    const request = tx.objectStore(storeName).delete(id);
    request.onsuccess = () => resolve();
    request.onerror = () => reject(request.error);
  });
}

async function idbClear(storeName) {
  const db = await openDemoDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readwrite");
    const request = tx.objectStore(storeName).clear();
    request.onsuccess = () => resolve();
    request.onerror = () => reject(request.error);
  });
}

async function seedDemoData() {
  await Promise.all([
    idbClear("clients"),
    idbClear("items"),
    idbClear("quotes"),
  ]);
  await Promise.all([
    Promise.all(demoSeed.clients.map(client => idbPut("clients", client))),
    Promise.all(demoSeed.items.map(item => idbPut("items", item))),
    Promise.all(demoSeed.quotes.map(quote => idbPut("quotes", quote))),
  ]);
}

async function ensureDemoData() {
  const [clients, items, quotes] = await Promise.all([
    idbReadAll("clients"),
    idbReadAll("items"),
    idbReadAll("quotes"),
  ]);
  if (!clients.length && !items.length && !quotes.length) {
    await seedDemoData();
  }
}

async function resetDemoData() {
  await seedDemoData();
  await loadClients();
  await loadItemsAsLines();
  await loadQuotes();
}

function hydrateQuote(quote, clients = currentClients) {
  const client = clients.find(item => item.id === quote.client_id) || {};
  const lines = (quote.lines || []).map(line => ({
    ...line,
    total: computeLineTotal(line.quantity, line.unit_price),
  }));
  const totals = computeQuoteTotals(lines, quote.tax_rate);
  return {
    ...quote,
    client_name: client.name || quote.client_name || "",
    company: client.company || quote.company || "",
    email: client.email || quote.email || "",
    phone: client.phone || quote.phone || "",
    lines,
    subtotal: roundMoney(quote.subtotal ?? totals.subtotal),
    tax_amount: roundMoney(quote.tax_amount ?? totals.taxAmount),
    total: roundMoney(quote.total ?? totals.total),
  };
}

const statusLabels = {
  draft: "Borrador",
  sent: "Enviado",
  accepted: "Aceptado",
  rejected: "Rechazado",
};

const statusActions = [
  { status: "sent", label: "Marcar como enviado" },
  { status: "accepted", label: "Aceptar" },
  { status: "rejected", label: "Rechazar" },
];

function money(value) {
  return `${Number(value).toFixed(2)} ${currentSettings.currency || "EUR"}`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function markdownToPlainText(value) {
  const headers = [
    "Resumen para cliente",
    "Valor principal",
    "Importe y entrega",
    "Siguiente paso",
  ];
  const headerPattern = new RegExp(`^(?:${headers.join("|")})\\s*$`, "im");
  let text = value
    .replace(/^###\s+/gm, "")
    .replace(/^##\s+/gm, "")
    .replace(/^#\s+/gm, "")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/\*([^*]+)\*/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
  text = text
    .split("\n")
    .filter(line => !headerPattern.test(line.trim()))
    .join("\n")
    .replace(/^[-*•]\s+/gm, "")
    .replace(/^\d+\.\s+/gm, "")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
  return text;
}

function renderMarkdown(value) {
  const lines = escapeHtml(value).split("\n");
  const html = [];
  let inList = false;
  const closeList = () => {
    if (inList) {
      html.push("</ul>");
      inList = false;
    }
  };
  const inline = line => line
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>");

  let tableRows = null;
  const flushTable = () => {
    if (!tableRows || tableRows.length < 2) {
      tableRows = null;
      return;
    }
    const headerCells = tableRows[0].split("|").filter(c => c.trim()).map(c => inline(c.trim()));
    const bodyRows = tableRows.slice(2).filter(r => !/^[-| ]+$/.test(r.replace(/\|/g, "")));
    let tableHtml = "<table><thead><tr>";
    headerCells.forEach(c => { tableHtml += `<th>${c}</th>`; });
    tableHtml += "</tr></thead><tbody>";
    bodyRows.forEach(row => {
      const cells = row.split("|").filter(c => c.trim()).map(c => inline(c.trim()));
      tableHtml += "<tr>";
      cells.forEach(c => { tableHtml += `<td>${c}</td>`; });
      tableHtml += "</tr>";
    });
    tableHtml += "</tbody></table>";
    html.push(tableHtml);
    tableRows = null;
  };

  lines.forEach(rawLine => {
    const line = rawLine.trim();
    if (line.startsWith("|") && line.endsWith("|")) {
      if (!tableRows) tableRows = [];
      tableRows.push(line);
      return;
    }
    flushTable();
    if (!line) {
      closeList();
      return;
    }
    if (line.startsWith("#### ")) {
      closeList();
      html.push(`<h5>${inline(line.slice(5))}</h5>`);
      return;
    }
    if (line.startsWith("### ")) {
      closeList();
      html.push(`<h4>${inline(line.slice(4))}</h4>`);
      return;
    }
    if (line.startsWith("## ")) {
      closeList();
      html.push(`<h3>${inline(line.slice(3))}</h3>`);
      return;
    }
    if (line.startsWith("# ")) {
      closeList();
      html.push(`<h3>${inline(line.slice(2))}</h3>`);
      return;
    }
    if (/^[-*]\s+/.test(line)) {
      if (!inList) {
        html.push("<ul>");
        inList = true;
      }
      html.push(`<li>${inline(line.replace(/^[-*]\s+/, ""))}</li>`);
      return;
    }
    if (/^\d+\.\s+/.test(line)) {
      if (!inList) {
        html.push("<ul>");
        inList = true;
      }
      html.push(`<li>${inline(line.replace(/^\d+\.\s+/, ""))}</li>`);
      return;
    }
    closeList();
    html.push(`<p>${inline(line)}</p>`);
  });
  flushTable();
  closeList();
  return html.join("");
}

function formatDate(value) {
  if (!value) return "Sin fecha";
  return new Intl.DateTimeFormat("es-ES", { dateStyle: "medium" }).format(new Date(value));
}

function defaultDeliveryDate() {
  const date = new Date();
  date.setDate(date.getDate() + 15);
  return date.toISOString().slice(0, 10);
}

async function api(path, options) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || "Error inesperado");
  }
  if (response.status === 204) return null;
  return response.json();
}

async function streamApi(path, payload, onChunk, signal) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload || {}),
    signal,
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || "Error inesperado");
  }
  if (!response.body) {
    onChunk(await response.text());
    return;
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
    onChunk(decoder.decode(value, { stream: true }));
  }
  const tail = decoder.decode();
  if (tail) onChunk(tail);
}

async function downloadBlob(path, payload, filename) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload || {}),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || "Error inesperado");
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

function showMessage(text, isError = false) {
  message.textContent = text;
  message.classList.toggle("error", isError);
}

function setClientCreateVisible(isVisible) {
  clientForm.classList.toggle("isVisible", isVisible);
  clientForm.querySelectorAll("input").forEach(input => {
    input.disabled = !isVisible;
  });
}

function selectDefaultClient() {
  const firstExisting = [...clientSelect.options].find(option => option.value !== "__new__");
  clientSelect.value = firstExisting ? firstExisting.value : "__new__";
  setClientCreateVisible(clientSelect.value === "__new__");
}

function addLine(description = "", quantity = 1, unitPrice = 0) {
  const row = document.createElement("div");
  row.className = "line";
  row.innerHTML = `
    <label>Concepto<input name="description" placeholder="Servicio o partida" value="${escapeHtml(description)}" required /></label>
    <label>Cantidad<input name="quantity" type="number" min="1" step="1" value="${parseInt(quantity, 10) || 1}" required /></label>
    <label>Precio<input name="unit_price" type="number" min="0" step="0.01" value="${unitPrice}" required /></label>
    <div class="lineTotal"><span>Precio Total</span><strong>${money((parseInt(quantity, 10) || 1) * Number(unitPrice || 0))}</strong></div>
    <button type="button" class="removeLine" aria-label="Eliminar línea">Eliminar línea</button>
  `;
  linesEl.appendChild(row);
}

function updateLineTotals() {
  linesEl.querySelectorAll(".line").forEach(row => {
    const quantity = parseInt(row.querySelector("[name='quantity']").value, 10) || 0;
    const price = Number(row.querySelector("[name='unit_price']").value) || 0;
    row.querySelector(".lineTotal strong").textContent = money(quantity * price);
  });
}

function getFilteredQuotes() {
  const term = searchInput.value.trim().toLowerCase();
  const status = statusFilter.value;
  return currentQuotes.filter(quote => {
    const haystack = [
      quote.number,
      quote.title,
      quote.client_name,
      quote.company,
      quote.email,
      quote.notes,
      ...quote.lines.map(line => line.description),
    ].join(" ").toLowerCase();
    return (!status || quote.status === status) && (!term || haystack.includes(term));
  });
}

async function loadSettings() {
  try {
    currentSettings = await api("/api/settings");
  } catch (error) {
    currentSettings = demoSeed.settings;
  }
  const company = currentSettings.company || {};
  companyBox.innerHTML = `
    <strong>${escapeHtml(company.name || "Empresa emisora")}</strong>
    <span>${escapeHtml(company.tax_id || "")} · ${escapeHtml(company.email || "")} · ${escapeHtml(company.phone || "")}</span>
  `;
  quoteForm.elements.tax_rate.value = currentSettings.tax_rate ?? 21;
  quoteForm.elements.delivery_date.min = new Date().toISOString().slice(0, 10);
}

async function loadClients() {
  currentClients = await idbReadAll("clients");
  const clients = [...currentClients].sort((a, b) => String(a.created_at || "").localeCompare(String(b.created_at || ""))).reverse();
  clientSelect.innerHTML = [
    `<option value="__new__">+ Crear nuevo cliente</option>`,
    ...clients.map(client =>
    `<option value="${client.id}">${escapeHtml(client.name)}${client.company ? ` · ${escapeHtml(client.company)}` : ""}</option>`
    ),
  ].join("");
  selectDefaultClient();
}

async function loadItemsAsLines() {
  currentItems = await idbReadAll("items");
  renderTemplateList();
  linesEl.innerHTML = "";
  currentItems.slice(0, 2).forEach(item => addLine(item.description, 1, item.unit_price));
}

async function loadItems() {
  currentItems = await idbReadAll("items");
  renderTemplateList();
}

async function loadQuotes() {
  const quotes = await idbReadAll("quotes");
  currentQuotes = quotes.map(quote => hydrateQuote(quote)).sort((a, b) => String(b.created_at || "").localeCompare(String(a.created_at || "")));
  renderAll();
}

function renderAll() {
  message.textContent = "";
  message.classList.remove("error");
  const filteredQuotes = getFilteredQuotes();
  renderSummary(currentQuotes);
  renderPipelineChart(currentQuotes);
  renderQuotes(filteredQuotes);
}

function renderQuotes(quotes) {
  quotesEl.innerHTML = quotes.length ? quotes.map(quote => `
    <article class="quote">
      <div class="quoteHead">
        <div>
          <strong>${escapeHtml(quote.number)} · ${escapeHtml(quote.title)}</strong>
          <p class="meta">${escapeHtml(quote.client_name)} · ${escapeHtml(quote.company || quote.email)} · creado ${formatDate(quote.created_at)}</p>
          <span class="status ${quote.status}">${statusLabels[quote.status] || quote.status}</span>
        </div>
        <div class="total">${money(quote.total)}</div>
      </div>
      <ul>${quote.lines.map(line => `<li>${escapeHtml(line.description)}: ${line.quantity} x ${money(line.unit_price)} = ${money(line.total)}</li>`).join("")}</ul>
      ${quote.notes ? `<div class="quoteNotes"><span>Notas</span><p>${escapeHtml(quote.notes)}</p></div>` : ""}
      <p class="meta">Subtotal ${money(quote.subtotal)} · IVA ${money(quote.tax_amount)} · entrega ${formatDate(quote.delivery_date)}</p>
      <div class="actions">
        ${renderStatusActions(quote)}
        <button data-view="${quote.id}">Ver detalle</button>
        <button data-ai-summary="${quote.id}">Resumen IA</button>
        <button data-ai-followup="${quote.id}">Email IA</button>
        <button data-duplicate="${quote.id}">Duplicar</button>
        <button class="buttonLink" type="button" data-download-pdf="${quote.id}">Exportar PDF</button>
        <button class="buttonLink" type="button" data-download-excel="${quote.id}">Exportar Excel</button>
        <div class="actionGroup">
          <button class="editAction" data-edit="${quote.id}"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg> Editar</button>
          <button class="deleteAction" data-delete="${quote.id}"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg> Eliminar</button>
        </div>
      </div>
    </article>
  `).join("") : "<p>No hay presupuestos con esos filtros.</p>";
}

function renderStatusActions(quote) {
  return statusActions.map(action => {
    const isActive = quote.status === action.status;
    const classes = ["statusAction", action.status, isActive ? "isActive" : ""].filter(Boolean).join(" ");
    const label = isActive ? `${action.label} ✓` : action.label;
    return `<button class="${classes}" data-id="${quote.id}" data-status="${action.status}" aria-pressed="${isActive}" ${isActive ? "disabled" : ""}>${label}</button>`;
  }).join("");
}

function renderSummary(quotes) {
  const accepted = quotes.filter(quote => quote.status === "accepted");
  const pending = quotes.filter(quote => ["draft", "sent"].includes(quote.status));
  const potential = pending.reduce((sum, quote) => sum + Number(quote.total), 0);
  const acceptedRevenue = accepted.reduce((sum, quote) => sum + Number(quote.total), 0);
  pipelineHint.textContent = `${quotes.length} presupuesto${quotes.length === 1 ? "" : "s"}`;
  summaryEl.innerHTML = `
    <article class="summaryCard"><span>Total</span><strong>${quotes.length}</strong></article>
    <article class="summaryCard"><span>Aceptados</span><strong>${accepted.length}</strong></article>
    <article class="summaryCard"><span>Pendientes</span><strong>${pending.length}</strong></article>
    <article class="summaryCard"><span>Potencial</span><strong>${money(potential)}</strong></article>
    <article class="summaryCard"><span>Facturado estimado</span><strong>${money(acceptedRevenue)}</strong></article>
  `;
}

function renderPipelineChart(quotes) {
  const counts = ["draft", "sent", "accepted", "rejected"].map(status => ({
    status,
    count: quotes.filter(quote => quote.status === status).length,
  }));
  const max = Math.max(1, ...counts.map(item => item.count));
  pipelineChart.innerHTML = counts.map(item => `
    <div class="barRow">
      <span>${statusLabels[item.status]}</span>
      <div class="barTrack"><div class="barFill ${item.status}" style="width:${(item.count / max) * 100}%"></div></div>
      <strong>${item.count}</strong>
    </div>
  `).join("");
}

function renderTemplateList() {
  const term = templateSearch.value.trim().toLowerCase();
  const items = currentItems.filter(item => {
    const haystack = [item.name, item.description, item.unit_price].join(" ").toLowerCase();
    return !term || haystack.includes(term);
  });
  templateList.innerHTML = items.length ? items.map(item => `
    <article class="templateCard">
      <div>
        <strong>${escapeHtml(item.name)}</strong>
        <p>${escapeHtml(item.description)}</p>
      </div>
      <div class="templateCardAction">
        <span>${money(item.unit_price)}</span>
        <div class="templateButtons">
          <button type="button" data-template="${item.id}" class="primaryButton">Insertar</button>
          <button type="button" data-delete-template="${item.id}" class="deleteTemplate">Borrar</button>
        </div>
      </div>
    </article>
  `).join("") : `<p class="emptyState">No hay plantillas que coincidan con la búsqueda.</p>`;
}

function openTemplatePicker() {
  templateSearch.value = "";
  setTemplateFormVisible(false);
  renderTemplateList();
  templateDialog.showModal();
  templateSearch.focus();
}

function setTemplateFormVisible(isVisible) {
  templateForm.hidden = !isVisible;
  toggleTemplateForm.textContent = isVisible ? "Ocultar formulario" : "+ Nueva plantilla";
  if (!isVisible) templateForm.reset();
}

function quotePayloadFromForm() {
  const form = new FormData(quoteForm);
  const descriptions = form.getAll("description");
  const quantities = form.getAll("quantity");
  const prices = form.getAll("unit_price");
  const lines = descriptions.map((description, index) => ({
    description,
    quantity: parseInt(quantities[index], 10),
    unit_price: Number(prices[index]),
  }));
  return {
    client_id: Number(form.get("client_id")),
    title: form.get("title"),
    delivery_date: form.get("delivery_date"),
    tax_rate: Number(form.get("tax_rate")),
    notes: form.get("notes"),
    lines,
  };
}

function validateLocalDeliveryDate(value) {
  const selected = new Date(`${value}T00:00:00`);
  if (Number.isNaN(selected.getTime())) throw new Error("Fecha de entrega no válida");
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  if (selected < today) throw new Error("La fecha de entrega no puede estar en el pasado");
  return value;
}

async function saveQuoteLocal(payload, quoteId = null) {
  const client = currentClients.find(item => item.id === Number(payload.client_id));
  if (!client) throw new Error("Cliente no encontrado");
  validateLocalDeliveryDate(payload.delivery_date);
  const lines = payload.lines.map(line => ({
    description: line.description,
    quantity: Number(line.quantity),
    unit_price: Number(line.unit_price),
    total: computeLineTotal(line.quantity, line.unit_price),
  }));
  const { subtotal, taxAmount, total } = computeQuoteTotals(lines, payload.tax_rate);

  if (quoteId) {
    const current = await idbGet("quotes", Number(quoteId));
    if (!current) throw new Error("Presupuesto no encontrado");
    const updated = {
      ...current,
      client_id: Number(payload.client_id),
      title: payload.title,
      delivery_date: payload.delivery_date,
      tax_rate: Number(payload.tax_rate),
      subtotal,
      tax_amount: taxAmount,
      total,
      notes: payload.notes,
      updated_at: isoDateTime(),
      lines,
    };
    await idbPut("quotes", updated);
    return hydrateQuote(updated);
  }

  const createdAt = isoDateTime();
  const base = {
    client_id: Number(payload.client_id),
    title: payload.title,
    valid_days: 15,
    delivery_date: payload.delivery_date,
    tax_rate: Number(payload.tax_rate),
    subtotal,
    tax_amount: taxAmount,
    total,
    notes: payload.notes,
    status: "draft",
    created_at: createdAt,
    updated_at: createdAt,
    sent_at: "",
    accepted_at: "",
    rejected_at: "",
    lines,
  };
  const id = await idbAdd("quotes", base);
  const number = `Q-${new Date().getUTCFullYear()}-${String(id).padStart(4, "0")}`;
  const created = { ...base, id, number };
  await idbPut("quotes", created);
  return hydrateQuote(created);
}

function openQuoteEditor(mode = "create") {
  editorEyebrow.textContent = mode === "edit" ? "Editar presupuesto" : "Nuevo presupuesto";
  editorTitle.textContent = mode === "edit" ? "Actualizar presupuesto" : "Crear presupuesto";
  quoteEditorDialog.showModal();
}

function closeQuoteEditor() {
  quoteEditorDialog.close();
}

function resetQuoteForm() {
  quoteForm.reset();
  quoteForm.elements.quote_id.value = "";
  quoteForm.elements.title.value = "Proyecto web y automatización";
  quoteForm.elements.delivery_date.value = defaultDeliveryDate();
  quoteForm.elements.tax_rate.value = currentSettings.tax_rate ?? 21;
  linesEl.innerHTML = "";
  currentItems.slice(0, 2).forEach(item => addLine(item.description, 1, item.unit_price));
  submitQuote.textContent = "Crear presupuesto";
  cancelEdit.hidden = true;
  editorEyebrow.textContent = "Nuevo presupuesto";
  editorTitle.textContent = "Crear presupuesto";
  selectDefaultClient();
}

function fillQuoteForm(quote) {
  if (!quote) return;
  quoteForm.elements.quote_id.value = quote.id;
  quoteForm.elements.client_id.value = quote.client_id;
  quoteForm.elements.title.value = quote.title;
  quoteForm.elements.delivery_date.value = quote.delivery_date || defaultDeliveryDate();
  quoteForm.elements.tax_rate.value = quote.tax_rate;
  quoteForm.elements.notes.value = quote.notes || "";
  linesEl.innerHTML = "";
  quote.lines.forEach(line => addLine(line.description, line.quantity, line.unit_price));
  submitQuote.textContent = `Guardar ${quote.number}`;
  cancelEdit.hidden = false;
  setClientCreateVisible(false);
  openQuoteEditor("edit");
}

function showQuoteDetail(quote) {
  if (!quote) return;
  document.querySelector("#modalTitle").textContent = `${quote.number} · ${quote.title}`;
  quoteDetail.innerHTML = `
    <div class="detailGrid">
      <section>
        <h3>Cliente</h3>
        <p>${escapeHtml(quote.client_name)}</p>
        <p class="meta">${escapeHtml(quote.company || quote.email)} · ${escapeHtml(quote.phone || "")}</p>
      </section>
      <section>
        <h3>Fechas</h3>
        <p>Creado: ${formatDate(quote.created_at)}</p>
        <p>Entrega: ${formatDate(quote.delivery_date)}</p>
        <p>Enviado: ${formatDate(quote.sent_at)}</p>
        <p>Aceptado: ${formatDate(quote.accepted_at)}</p>
      </section>
    </div>
    <table class="detailTable">
      <thead><tr><th>Concepto</th><th>Cantidad</th><th>Precio</th><th>Total</th></tr></thead>
      <tbody>${quote.lines.map(line => `<tr><td>${escapeHtml(line.description)}</td><td>${line.quantity}</td><td>${money(line.unit_price)}</td><td>${money(line.total)}</td></tr>`).join("")}</tbody>
    </table>
    <div class="totalsBox">
      <p>Subtotal <strong>${money(quote.subtotal)}</strong></p>
      <p>IVA <strong>${money(quote.tax_amount)}</strong></p>
      <p>Total <strong>${money(quote.total)}</strong></p>
    </div>
    ${quote.notes ? `<div class="quoteNotes"><span>Notas</span><p>${escapeHtml(quote.notes)}</p></div>` : ""}
    <div class="actions">
      <button class="buttonLink" type="button" data-download-pdf="${quote.id}">Descargar PDF</button>
      <button class="buttonLink" type="button" data-download-excel="${quote.id}">Descargar Excel</button>
    </div>
  `;
  quoteDialog.showModal();
}

async function saveQuickClient() {
  const inputs = clientForm.querySelectorAll("input");
  const payload = Object.fromEntries([...inputs].map(input => [input.name, input.value.trim()]));
  if (!payload.name || !payload.email) {
    showMessage("Indica nombre y email para crear el cliente.", true);
    return;
  }
  try {
    const createdAt = isoDateTime();
    const created = await idbAdd("clients", { ...payload, created_at: createdAt });
    inputs.forEach(input => {
      input.value = "";
    });
    await loadClients();
    clientSelect.value = String(created);
    setClientCreateVisible(false);
    showMessage("Cliente guardado.");
  } catch (error) {
    showMessage(error.message, true);
  }
}

quoteForm.addEventListener("submit", async event => {
  event.preventDefault();
  const quoteId = quoteForm.elements.quote_id.value;
  if (quoteForm.elements.client_id.value === "__new__") {
    showMessage("Guarda primero el nuevo cliente o selecciona uno existente.", true);
    return;
  }
  try {
    const quote = await saveQuoteLocal(quotePayloadFromForm(), quoteId || null);
    showMessage(quoteId ? `Presupuesto ${quote.number} actualizado.` : `Presupuesto ${quote.number} creado.`);
    resetQuoteForm();
    closeQuoteEditor();
    await loadQuotes();
  } catch (error) {
    showMessage(error.message, true);
  }
});

quotesEl.addEventListener("click", async event => {
  const button = event.target.closest("[data-status]");
  const duplicate = event.target.closest("[data-duplicate]");
  const deleteButton = event.target.closest("[data-delete]");
  const editButton = event.target.closest("[data-edit]");
  const viewButton = event.target.closest("[data-view]");
  const aiSummary = event.target.closest("[data-ai-summary]");
  const aiFollowup = event.target.closest("[data-ai-followup]");
  try {
    if (button) {
      const quote = await idbGet("quotes", Number(button.dataset.id));
      if (!quote) throw new Error("Presupuesto no encontrado");
      const timestamp = isoDateTime();
      const updated = {
        ...quote,
        status: button.dataset.status,
        sent_at: button.dataset.status === "sent" ? timestamp : "",
        accepted_at: button.dataset.status === "accepted" ? timestamp : "",
        rejected_at: button.dataset.status === "rejected" ? timestamp : "",
        updated_at: timestamp,
      };
      await idbPut("quotes", updated);
      showMessage(`Estado actualizado a ${statusLabels[button.dataset.status]}.`);
      await loadQuotes();
      return;
    }
    if (duplicate) {
      await duplicateQuote(Number(duplicate.dataset.duplicate));
      return;
    }
    if (editButton) {
      fillQuoteForm(currentQuotes.find(item => item.id === Number(editButton.dataset.edit)));
      return;
    }
    if (viewButton) {
      showQuoteDetail(currentQuotes.find(item => item.id === Number(viewButton.dataset.view)));
      return;
    }
    if (aiSummary) {
      await openSummaryChat(aiSummary.dataset.aiSummary);
      return;
    }
    if (aiFollowup) {
      await openEmailAi(aiFollowup.dataset.aiFollowup);
      return;
    }
    if (event.target.closest("[data-download-pdf]")) {
      await exportQuote(Number(event.target.closest("[data-download-pdf]").dataset.downloadPdf), "pdf");
      return;
    }
    if (event.target.closest("[data-download-excel]")) {
      await exportQuote(Number(event.target.closest("[data-download-excel]").dataset.downloadExcel), "excel");
      return;
    }
    if (deleteButton) {
      await deleteQuote(Number(deleteButton.dataset.delete));
    }
  } catch (error) {
    showMessage(error.message, true);
  }
});

async function duplicateQuote(quoteId) {
  const quote = currentQuotes.find(item => item.id === quoteId);
  if (!quote) return;
  const deliveryDate = (() => {
    const selected = new Date(`${quote.delivery_date || ""}T00:00:00`);
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return Number.isNaN(selected.getTime()) || selected < today ? defaultDeliveryDate() : quote.delivery_date;
  })();
  const payload = {
    client_id: quote.client_id,
    title: `${quote.title} (copia)`,
    delivery_date: deliveryDate,
    tax_rate: quote.tax_rate,
    notes: quote.notes,
    lines: quote.lines.map(line => ({
      description: line.description,
      quantity: line.quantity,
      unit_price: line.unit_price,
    })),
  };
  const created = await saveQuoteLocal(payload);
  showMessage(`Presupuesto duplicado como ${created.number}.`);
  await loadQuotes();
}

async function deleteQuote(quoteId) {
  const quote = currentQuotes.find(item => item.id === quoteId);
  if (!quote) return;
  const confirmed = window.confirm(`Eliminar ${quote.number}? Esta accion no se puede deshacer.`);
  if (!confirmed) return;
  await idbDelete("quotes", quoteId);
  showMessage(`Presupuesto ${quote.number} eliminado.`);
  await loadQuotes();
}

async function exportFiltered(format) {
  const filtered = getFilteredQuotes();
  if (!filtered.length) {
    showMessage("No hay presupuestos visibles para exportar.", true);
    return;
  }
  const path = format === "excel" ? "/api/quotes/excel" : "/api/quotes/pdf";
  const filename = format === "excel" ? "presupuestos-filtrados.xlsx" : "presupuestos-filtrados.pdf";
  await downloadBlob(path, { quotes: filtered }, filename);
}

async function exportQuote(quoteId, format) {
  const quote = currentQuotes.find(item => item.id === Number(quoteId));
  if (!quote) return;
  const path = format === "excel" ? `/api/quotes/${quote.id}/excel` : `/api/quotes/${quote.id}/pdf`;
  const filename = format === "excel" ? `${quote.number}.xlsx` : `${quote.number}.pdf`;
  await downloadBlob(path, quote, filename);
}

let aiLoading = false;
let currentController = null;
function abortStream() {
  if (currentController) {
    currentController.abort();
    currentController = null;
  }
}
function setAiLoading(loading) {
  aiLoading = loading;
  const elements = [
    aiChatInput,
    aiChatForm.querySelector("button[type='submit']"),
    summarizeDraftButton,
    aiAnalyzeButton,
    ...document.querySelectorAll("[data-ai-summary], [data-ai-followup]"),
  ];
  elements.forEach(el => { if (el) el.disabled = loading; });
  const stopBtn = document.querySelector("#stopAiButton");
  if (stopBtn) stopBtn.hidden = !loading;
}

function setAiDrawerOpen(isOpen) {
  aiDrawer.classList.toggle("isOpen", isOpen);
  aiDrawer.setAttribute("aria-hidden", String(!isOpen));
}

function appendDrawerMessage(role, text) {
  const messageEl = document.createElement("article");
  messageEl.className = `drawerMessage ${role}`;
  messageEl.innerHTML = `<span>${role === "user" ? "Tú" : "Llama 3.1:8B"}</span><div class="markdownBody"></div>`;
  const body = messageEl.querySelector(".markdownBody");
  body.dataset.raw = text;
  body.innerHTML = role === "assistant" ? renderMarkdown(text) : `<p>${escapeHtml(text)}</p>`;
  aiDrawerMessages.appendChild(messageEl);
  aiDrawerMessages.scrollTop = aiDrawerMessages.scrollHeight;
  return body;
}

function appendMarkdownChunk(target, chunk) {
  target.dataset.raw = `${target.dataset.raw || ""}${chunk}`;
  target.innerHTML = renderMarkdown(target.dataset.raw);
  aiDrawerMessages.scrollTop = aiDrawerMessages.scrollHeight;
}

function filteredAiPayload(extra = {}) {
  const filtered = getFilteredQuotes();
  return {
    quotes: filtered,
    ...extra,
  };
}

async function runAnalysisChat() {
  const filtered = getFilteredQuotes();
  if (!filtered.length) {
    showMessage("No hay presupuestos visibles para analizar.", true);
    return;
  }
  setAiDrawerOpen(true);
  aiDrawerMessages.innerHTML = "";
  appendDrawerMessage(
    "user",
    `Analiza ${filtered.length} presupuesto${filtered.length === 1 ? "" : "s"} visibles y dime cuáles son prioritarios.`
  );
  const answer = appendDrawerMessage("assistant", "");
  abortStream();
  currentController = new AbortController();
  setAiLoading(true);
  try {
    await streamApi("/api/ai/analyze/stream", filteredAiPayload(), chunk => appendMarkdownChunk(answer, chunk), currentController.signal);
  } catch (error) {
    if (error.name !== "AbortError") appendMarkdownChunk(answer, error.message);
  } finally {
    currentController = null;
    setAiLoading(false);
  }
}

async function openEmailAi(quoteId) {
  const quote = currentQuotes.find(item => item.id === Number(quoteId));
  emailDialogTitle.textContent = quote ? `Email para ${quote.client_name}` : "Seguimiento comercial";
  emailState.textContent = "Cargando datos en el modelo...";
  emailState.hidden = false;
  emailOutput.value = "";
  emailDialog.showModal();
  abortStream();
  currentController = new AbortController();
  setAiLoading(true);
  let hasStarted = false;
  try {
    await streamApi(`/api/quotes/${quoteId}/ai-followup/stream`, quote || {}, chunk => {
      if (currentController?.signal.aborted) return;
      if (!hasStarted) {
        hasStarted = true;
        emailState.hidden = true;
      }
      emailOutput.value += chunk;
      emailOutput.scrollTop = emailOutput.scrollHeight;
    }, currentController.signal);
    emailOutput.focus();
  } catch (error) {
    if (error.name === "AbortError") return;
    if (!hasStarted) emailState.textContent = error.message;
    else emailState.hidden = false;
    emailState.textContent = error.message;
  } finally {
    currentController = null;
    setAiLoading(false);
  }
}

async function openSummaryChat(quoteId) {
  const quote = currentQuotes.find(item => item.id === Number(quoteId));
  setAiDrawerOpen(true);
  aiDrawerMessages.innerHTML = "";
  appendDrawerMessage("user", `Resume el presupuesto ${quote ? quote.number : ""} y dime el siguiente paso recomendado.`);
  const answer = appendDrawerMessage("assistant", "");
  abortStream();
  currentController = new AbortController();
  setAiLoading(true);
  try {
    await streamApi(`/api/quotes/${quoteId}/ai-summary/stream`, quote || {}, chunk => appendMarkdownChunk(answer, chunk), currentController.signal);
  } catch (error) {
    if (error.name !== "AbortError") appendMarkdownChunk(answer, error.message);
  } finally {
    currentController = null;
    setAiLoading(false);
  }
}

async function summarizeDraftQuote() {
  if (quoteForm.elements.client_id.value === "__new__") {
    showMessage("Guarda primero el nuevo cliente o selecciona uno existente.", true);
    return;
  }
  const textarea = quoteForm.elements.notes;
  textarea.value = "Generando resumen con Llama 3.1:8B...";
  abortStream();
  currentController = new AbortController();
  setAiLoading(true);
  try {
    let text = "";
    await streamApi("/api/ai/quote-draft-summary/stream", quotePayloadFromForm(), chunk => {
      if (currentController?.signal.aborted) return;
      text += chunk;
      textarea.value = markdownToPlainText(text);
    }, currentController.signal);
  } catch (error) {
    if (error.name === "AbortError") return;
    textarea.value = `Error: ${error.message}`;
  } finally {
    currentController = null;
    setAiLoading(false);
  }
}

async function sendChatMessage(event) {
  event.preventDefault();
  const text = aiChatInput.value.trim();
  if (!text || aiLoading) return;
  aiChatInput.value = "";
  setAiDrawerOpen(true);
  appendDrawerMessage("user", text);
  const answer = appendDrawerMessage("assistant", "");
  abortStream();
  currentController = new AbortController();
  setAiLoading(true);
  try {
    await streamApi("/api/ai/chat", filteredAiPayload({ message: text }), chunk => appendMarkdownChunk(answer, chunk), currentController.signal);
  } catch (error) {
    if (error.name !== "AbortError") appendMarkdownChunk(answer, error.message);
  } finally {
    currentController = null;
    setAiLoading(false);
  }
}

async function copyEmailText() {
  const text = emailOutput.value.trim();
  if (!text) {
    showMessage("Todavía no hay texto para copiar.", true);
    return;
  }
  await navigator.clipboard.writeText(text);
  showMessage("Email copiado al portapapeles.");
}

function openChartsDialog() {
  const dialog = document.querySelector("#chartsDialog");
  dialog.showModal();
  setTimeout(() => renderCharts(), 100);
}

let chartsInstance = { bar: null, pie: null, line: null };

function renderCharts() {
  const quotes = currentQuotes;
  const statuses = ["draft", "sent", "accepted", "rejected"];
  const labels = { draft: "Borrador", sent: "Enviado", accepted: "Aceptado", rejected: "Rechazado" };
  const colors = { draft: "#1f6f64", sent: "#3f66a3", accepted: "#24824f", rejected: "#a13b2b" };

  const counts = statuses.map(s => quotes.filter(q => q.status === s).length);
  const revenues = statuses.map(s => quotes.filter(q => q.status === s).reduce((sum, q) => sum + Number(q.total), 0));
  const statusLabels = statuses.map(s => labels[s]);

  if (chartsInstance.bar) chartsInstance.bar.destroy();
  if (chartsInstance.pie) chartsInstance.pie.destroy();
  if (chartsInstance.line) chartsInstance.line.destroy();

  const barCtx = document.querySelector("#chartBar").getContext("2d");
  chartsInstance.bar = new Chart(barCtx, {
    type: "bar",
    data: {
      labels: statusLabels,
      datasets: [{ label: "Presupuestos", data: counts, backgroundColor: statuses.map(s => colors[s]), borderRadius: 4 }],
    },
    options: { responsive: true, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } } } },
  });

  const pieCtx = document.querySelector("#chartPie").getContext("2d");
  chartsInstance.pie = new Chart(pieCtx, {
    type: "doughnut",
    data: {
      labels: statusLabels,
      datasets: [{ data: revenues, backgroundColor: statuses.map(s => colors[s]), borderWidth: 0 }],
    },
    options: { responsive: true, plugins: { legend: { position: "bottom" } } },
  });

  const lineCtx = document.querySelector("#chartLine").getContext("2d");
  const sorted = [...quotes].sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
  chartsInstance.line = new Chart(lineCtx, {
    type: "line",
    data: {
      labels: sorted.map(q => q.number),
      datasets: [{
        label: "Importe (EUR)",
        data: sorted.map(q => Number(q.total)),
        borderColor: "#1f6f64",
        backgroundColor: sorted.map(q => colors[q.status] || "#1f6f64"),
        pointBackgroundColor: sorted.map(q => colors[q.status] || "#1f6f64"),
        pointRadius: 5,
        borderWidth: 2,
        tension: 0.1,
      }],
    },
    options: { responsive: true, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } },
  });
}

document.querySelector("#addLine").addEventListener("click", () => addLine());
linesEl.addEventListener("click", event => {
  const removeButton = event.target.closest(".removeLine");
  if (!removeButton) return;
  const rows = linesEl.querySelectorAll(".line");
  if (rows.length === 1) {
    showMessage("El presupuesto necesita al menos una línea.", true);
    return;
  }
  removeButton.closest(".line").remove();
});
linesEl.addEventListener("input", event => {
  if (event.target.matches("[name='quantity'], [name='unit_price']")) {
    if (event.target.name === "quantity") event.target.value = Math.max(1, parseInt(event.target.value, 10) || 1);
    updateLineTotals();
  }
});
openTemplates.addEventListener("click", openTemplatePicker);
closeTemplates.addEventListener("click", () => templateDialog.close());
templateSearch.addEventListener("input", renderTemplateList);
toggleTemplateForm.addEventListener("click", () => setTemplateFormVisible(templateForm.hidden));
cancelTemplateForm.addEventListener("click", () => setTemplateFormVisible(false));
templateForm.addEventListener("submit", async event => {
  event.preventDefault();
  const form = new FormData(templateForm);
  const payload = {
    name: form.get("name").trim(),
    description: form.get("description").trim(),
    unit_price: Number(form.get("unit_price")),
  };
  if (!payload.name || !payload.description) {
    showMessage("Indica nombre y descripción para guardar la plantilla.", true);
    return;
  }
  try {
    await idbAdd("items", payload);
    showMessage(`Plantilla "${payload.name}" guardada.`);
    setTemplateFormVisible(false);
    await loadItems();
  } catch (error) {
    showMessage(error.message, true);
  }
});
templateList.addEventListener("click", async event => {
  const button = event.target.closest("[data-template]");
  const deleteButton = event.target.closest("[data-delete-template]");
  try {
    if (button) {
      const item = currentItems.find(entry => entry.id === Number(button.dataset.template));
      if (!item) return;
      addLine(item.description, 1, item.unit_price);
      showMessage(`Plantilla "${item.name}" añadida al presupuesto.`);
      templateDialog.close();
      return;
    }
    if (deleteButton) {
      const item = currentItems.find(entry => entry.id === Number(deleteButton.dataset.deleteTemplate));
      if (!item) return;
      const confirmed = window.confirm(`Borrar la plantilla "${item.name}"?`);
      if (!confirmed) return;
      await idbDelete("items", item.id);
      showMessage(`Plantilla "${item.name}" borrada.`);
      await loadItems();
    }
  } catch (error) {
    showMessage(error.message, true);
  }
});
document.querySelector("#stopAiButton").addEventListener("click", abortStream);
window.addEventListener("beforeunload", abortStream);
newQuoteButton.addEventListener("click", () => {
  resetQuoteForm();
  openQuoteEditor("create");
});
closeEditor.addEventListener("click", () => {
  abortStream();
  closeQuoteEditor();
});
cancelEdit.addEventListener("click", () => {
  abortStream();
  resetQuoteForm();
  closeQuoteEditor();
});
summarizeDraftButton.addEventListener("click", summarizeDraftQuote);
saveClientButton.addEventListener("click", saveQuickClient);
clientSelect.addEventListener("change", () => setClientCreateVisible(clientSelect.value === "__new__"));
searchInput.addEventListener("input", renderAll);
statusFilter.addEventListener("change", renderAll);
closeModal.addEventListener("click", () => quoteDialog.close());
aiAnalyzeButton.addEventListener("click", runAnalysisChat);
document.querySelector("#chartsButton").addEventListener("click", openChartsDialog);
document.querySelector("#resetDemoButton").addEventListener("click", async () => {
  const confirmed = window.confirm("Esto borrará tus cambios locales y restaurará la demo por defecto. ¿Continuar?");
  if (!confirmed) return;
  try {
    abortStream();
    quoteDialog.close();
    quoteEditorDialog.close();
    templateDialog.close();
    emailDialog.close();
    await resetDemoData();
    showMessage("Demo restablecida.");
  } catch (error) {
    showMessage(error.message, true);
  }
});
const chartsDialog = document.querySelector("#chartsDialog");
document.querySelector("#closeCharts").addEventListener("click", () => {
  Object.values(chartsInstance).forEach(c => { if (c) c.destroy(); });
  chartsInstance = { bar: null, pie: null, line: null };
  chartsDialog.close();
});
chartsDialog.addEventListener("close", () => {
  Object.values(chartsInstance).forEach(c => { if (c) c.destroy(); });
  chartsInstance = { bar: null, pie: null, line: null };
});
exportPdfButton.addEventListener("click", async () => {
  try {
    await exportFiltered("pdf");
  } catch (error) {
    showMessage(error.message, true);
  }
});
exportExcelButton.addEventListener("click", async () => {
  try {
    await exportFiltered("excel");
  } catch (error) {
    showMessage(error.message, true);
  }
});
quoteDetail.addEventListener("click", async event => {
  try {
    const pdfButton = event.target.closest("[data-download-pdf]");
    const excelButton = event.target.closest("[data-download-excel]");
    if (pdfButton) {
      await exportQuote(Number(pdfButton.dataset.downloadPdf), "pdf");
      return;
    }
    if (excelButton) {
      await exportQuote(Number(excelButton.dataset.downloadExcel), "excel");
    }
  } catch (error) {
    showMessage(error.message, true);
  }
});
closeAiDrawer.addEventListener("click", () => {
  abortStream();
  setAiDrawerOpen(false);
});
document.querySelector("#toggleAiDrawer").addEventListener("click", () => {
  setAiDrawerOpen(aiDrawer.classList.contains("isOpen") ? false : true);
});
aiChatForm.addEventListener("submit", sendChatMessage);
aiChatInput.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    aiChatForm.requestSubmit();
  }
});
closeEmailDialog.addEventListener("click", () => {
  abortStream();
  emailDialog.close();
});
copyEmailButton.addEventListener("click", copyEmailText);

ensureDemoData().then(loadSettings).then(loadClients).then(loadItemsAsLines).then(loadQuotes).catch(error => showMessage(error.message, true));
