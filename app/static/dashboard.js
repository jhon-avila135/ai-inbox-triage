"use strict";

const URGENCY = { high: "Urgente", medium: "Media", low: "Baja" };
const SENTIMENT = { positive: "Positivo 🙂", neutral: "Neutral", negative: "Negativo 😟" };
const STATUS = { pending_review: "Por revisar", approved: "Respuesta aprobada", archived: "Archivado" };
const CHANNEL = { email: "Correo", web_form: "Formulario web", whatsapp: "WhatsApp", other: "Otro" };

let categories = {};
let messages = [];
let activeCategory = "";
let selectedId = null;

const $ = (id) => document.getElementById(id);

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

function pill(text, kind) {
  const span = document.createElement("span");
  span.className = `pill${kind ? ` pill--${kind}` : ""}`;
  span.textContent = text;
  return span;
}

function categoryLabel(key) {
  return categories[key] || "Sin clasificar";
}

function renderFilters() {
  const nav = $("filters");
  nav.innerHTML = "";
  const options = [["", "Todos"], ...Object.entries(categories)];
  for (const [key, label] of options) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.classList.toggle("is-active", key === activeCategory);
    button.addEventListener("click", () => {
      activeCategory = key;
      refresh();
    });
    nav.appendChild(button);
  }
}

function renderStats(stats) {
  $("stat-pending").textContent = stats.pending;
  $("stat-urgent").textContent = stats.urgent;
  $("stat-leads").textContent = stats.sales_leads;
  $("stat-total").textContent = stats.total;
}

function renderList() {
  const list = $("message-list");
  list.innerHTML = "";
  $("empty-inbox").hidden = messages.length > 0;

  for (const message of messages) {
    const item = document.createElement("li");
    item.className = `message-card urgency-${message.urgency || "high"}`;
    item.classList.toggle("is-selected", message.id === selectedId);
    item.classList.toggle("is-done", message.status !== "pending_review");

    const top = document.createElement("div");
    top.className = "message-card__top";
    const sender = document.createElement("span");
    sender.className = "message-card__sender";
    sender.textContent = message.sender_name;
    top.append(sender, pill(URGENCY[message.urgency] || "Urgente", message.urgency));

    const summary = document.createElement("p");
    summary.className = "message-card__summary";
    summary.textContent = message.summary;

    const tags = document.createElement("div");
    tags.className = "message-card__tags";
    tags.append(pill(categoryLabel(message.category), message.category === "sales_lead" ? "lead" : ""));
    tags.append(pill(CHANNEL[message.channel] || message.channel));
    if (message.status !== "pending_review") tags.append(pill(STATUS[message.status], "ok"));

    item.append(top, summary, tags);
    item.addEventListener("click", () => select(message.id));
    list.appendChild(item);
  }
}

function fact(label, value) {
  const div = document.createElement("div");
  div.className = "fact";
  const span = document.createElement("span");
  span.textContent = label;
  div.append(span, value || "—");
  return div;
}

function renderDetail() {
  const message = messages.find((m) => m.id === selectedId);
  $("detail").hidden = !message;
  if (!message) return;

  $("detail-sender").textContent = message.sender_name;
  $("detail-meta").textContent = `${CHANNEL[message.channel] || message.channel} · ${new Date(message.received_at).toLocaleString("es-EC")}`;
  $("detail-status").textContent = STATUS[message.status];
  $("detail-subject").textContent = message.subject;
  $("detail-body").textContent = message.body;
  $("detail-summary").textContent = message.error ? `${message.summary} (${message.error})` : message.summary;
  $("detail-reply").value = message.reply_draft;
  $("detail-feedback").textContent = "";

  const facts = $("detail-facts");
  facts.innerHTML = "";
  facts.append(
    fact("Categoría", categoryLabel(message.category)),
    fact("Urgencia", URGENCY[message.urgency]),
    fact("Sentimiento", SENTIMENT[message.sentiment]),
    fact("N.º de pedido", message.order_number),
    fact("Equipo", message.team),
    fact("¿Necesita una persona?", message.needs_human ? "Sí" : "No"),
  );
}

function select(id) {
  selectedId = id;
  renderList();
  renderDetail();
}

async function refresh() {
  renderFilters();
  const query = activeCategory ? `?category=${encodeURIComponent(activeCategory)}` : "";
  const data = await api(`/api/messages${query}`);
  messages = data.messages;
  renderStats(data.stats);
  if (!messages.some((m) => m.id === selectedId)) selectedId = messages[0]?.id ?? null;
  renderList();
  renderDetail();
}

async function updateSelected(changes, feedback) {
  await api(`/api/messages/${selectedId}`, { method: "PATCH", body: JSON.stringify(changes) });
  await refresh();
  $("detail-feedback").textContent = feedback;
}

$("approve").addEventListener("click", () =>
  updateSelected({ status: "approved", reply_draft: $("detail-reply").value }, "Respuesta aprobada y guardada."));

$("archive").addEventListener("click", () => updateSelected({ status: "archived" }, "Mensaje archivado."));

$("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($("detail-reply").value);
    $("detail-feedback").textContent = "Respuesta copiada al portapapeles.";
  } catch {
    $("detail-feedback").textContent = "No se pudo copiar; selecciona el texto y cópialo a mano.";
  }
});

$("load-samples").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "Clasificando mensajes…";
  try {
    await api("/api/demo/load-samples", { method: "POST" });
    activeCategory = "";
    selectedId = null;
    await refresh();
  } finally {
    button.disabled = false;
    button.textContent = "Cargar mensajes de ejemplo";
  }
});

const compose = $("compose");
$("open-compose").addEventListener("click", () => compose.showModal());
$("close-compose").addEventListener("click", () => compose.close());
$("compose-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const created = await api("/api/messages", { method: "POST", body: JSON.stringify(Object.fromEntries(form)) });
  compose.close();
  activeCategory = "";
  selectedId = created.id;
  await refresh();
});

async function init() {
  const info = await api("/api/business");
  categories = info.categories;
  $("business-name").textContent = info.name;
  document.title = `${info.name} · Bandeja inteligente`;
  $("mode-label").textContent = info.mode === "demo" ? "modo demo (reglas, sin IA)" : "clasificación con IA";
  await refresh();
}

init();
