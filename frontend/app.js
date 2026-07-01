const clientForm = document.querySelector("#clientForm");
const quoteForm = document.querySelector("#quoteForm");
const clientSelect = document.querySelector("#clientSelect");
const quotesEl = document.querySelector("#quotes");
const linesEl = document.querySelector("#lines");
const message = document.querySelector("#message");
const printButton = document.querySelector("#printButton");
const summaryEl = document.querySelector("#summary");
const pipelineHint = document.querySelector("#pipelineHint");
const submitQuote = document.querySelector("#submitQuote");
const cancelEdit = document.querySelector("#cancelEdit");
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

let currentQuotes = [];
let currentItems = [];
let currentSettings = { currency: "EUR", company: {} };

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

function formatDate(value) {
  if (!value) return "Sin fecha";
  return new Intl.DateTimeFormat("es-ES", { dateStyle: "medium" }).format(new Date(value));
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
    <label>Cantidad<input name="quantity" type="number" min="0.1" step="0.1" value="${quantity}" required /></label>
    <label>Precio<input name="unit_price" type="number" min="0" step="0.01" value="${unitPrice}" required /></label>
    <button type="button" class="removeLine" aria-label="Eliminar línea">Eliminar línea</button>
  `;
  linesEl.appendChild(row);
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
  currentSettings = await api("/api/settings");
  const company = currentSettings.company || {};
  companyBox.innerHTML = `
    <strong>${escapeHtml(company.name || "Empresa emisora")}</strong>
    <span>${escapeHtml(company.tax_id || "")} · ${escapeHtml(company.email || "")} · ${escapeHtml(company.phone || "")}</span>
  `;
  quoteForm.elements.tax_rate.value = currentSettings.tax_rate ?? 21;
}

async function loadClients() {
  const clients = await api("/api/clients");
  clientSelect.innerHTML = [
    `<option value="__new__">+ Crear nuevo cliente</option>`,
    ...clients.map(client =>
    `<option value="${client.id}">${escapeHtml(client.name)}${client.company ? ` · ${escapeHtml(client.company)}` : ""}</option>`
    ),
  ].join("");
  selectDefaultClient();
}

async function loadItemsAsLines() {
  currentItems = await api("/api/items");
  renderTemplateList();
  linesEl.innerHTML = "";
  currentItems.slice(0, 2).forEach(item => addLine(item.description, 1, item.unit_price));
}

async function loadItems() {
  currentItems = await api("/api/items");
  renderTemplateList();
}

async function loadQuotes() {
  currentQuotes = await api("/api/quotes");
  renderAll();
}

function renderAll() {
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
      <p class="meta">Subtotal ${money(quote.subtotal)} · IVA ${money(quote.tax_amount)} · válido ${quote.valid_days} días</p>
      <div class="actions">
        ${renderStatusActions(quote)}
        <button data-view="${quote.id}">Ver detalle</button>
        <button data-edit="${quote.id}">Editar</button>
        <button data-duplicate="${quote.id}">Duplicar</button>
        <a class="buttonLink" href="/api/quotes/${quote.id}/pdf" target="_blank" rel="noreferrer">Exportar PDF</a>
        <button class="deleteAction" data-delete="${quote.id}">Eliminar</button>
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
    quantity: Number(quantities[index]),
    unit_price: Number(prices[index]),
  }));
  return {
    client_id: Number(form.get("client_id")),
    title: form.get("title"),
    valid_days: Number(form.get("valid_days")),
    tax_rate: Number(form.get("tax_rate")),
    notes: form.get("notes"),
    lines,
  };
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
  quoteForm.elements.valid_days.value = "15";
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
  quoteForm.elements.valid_days.value = quote.valid_days;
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
    <div class="actions"><a class="buttonLink" href="/api/quotes/${quote.id}/pdf" target="_blank" rel="noreferrer">Descargar PDF</a></div>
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
    const created = await api("/api/clients", { method: "POST", body: JSON.stringify(payload) });
    inputs.forEach(input => {
      input.value = "";
    });
    await loadClients();
    clientSelect.value = String(created.id);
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
  const method = quoteId ? "PUT" : "POST";
  const path = quoteId ? `/api/quotes/${quoteId}` : "/api/quotes";
  try {
    const quote = await api(path, { method, body: JSON.stringify(quotePayloadFromForm()) });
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
  try {
    if (button) {
      await api(`/api/quotes/${button.dataset.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: button.dataset.status }),
      });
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
  const payload = {
    client_id: quote.client_id,
    title: `${quote.title} (copia)`,
    valid_days: quote.valid_days,
    tax_rate: quote.tax_rate,
    notes: quote.notes,
    lines: quote.lines.map(line => ({
      description: line.description,
      quantity: line.quantity,
      unit_price: line.unit_price,
    })),
  };
  const created = await api("/api/quotes", { method: "POST", body: JSON.stringify(payload) });
  showMessage(`Presupuesto duplicado como ${created.number}.`);
  await loadQuotes();
}

async function deleteQuote(quoteId) {
  const quote = currentQuotes.find(item => item.id === quoteId);
  if (!quote) return;
  const confirmed = window.confirm(`Eliminar ${quote.number}? Esta accion no se puede deshacer.`);
  if (!confirmed) return;
  await api(`/api/quotes/${quoteId}`, { method: "DELETE" });
  showMessage(`Presupuesto ${quote.number} eliminado.`);
  await loadQuotes();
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
    await api("/api/items", { method: "POST", body: JSON.stringify(payload) });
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
      await api(`/api/items/${item.id}`, { method: "DELETE" });
      showMessage(`Plantilla "${item.name}" borrada.`);
      await loadItems();
    }
  } catch (error) {
    showMessage(error.message, true);
  }
});
newQuoteButton.addEventListener("click", () => {
  resetQuoteForm();
  openQuoteEditor("create");
});
closeEditor.addEventListener("click", closeQuoteEditor);
cancelEdit.addEventListener("click", () => {
  resetQuoteForm();
  closeQuoteEditor();
});
saveClientButton.addEventListener("click", saveQuickClient);
clientSelect.addEventListener("change", () => setClientCreateVisible(clientSelect.value === "__new__"));
searchInput.addEventListener("input", renderAll);
statusFilter.addEventListener("change", renderAll);
closeModal.addEventListener("click", () => quoteDialog.close());
printButton.addEventListener("click", () => window.print());

loadSettings().then(loadClients).then(loadItemsAsLines).then(loadQuotes).catch(error => showMessage(error.message, true));
