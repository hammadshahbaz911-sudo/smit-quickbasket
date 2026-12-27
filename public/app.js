const API_BASE = localStorage.getItem("qb_api_base") || (
  ["localhost", "127.0.0.1"].includes(location.hostname) && location.port !== "8000"
    ? "http://localhost:8000"
    : ""
);
const els = {
  loginPanel: document.getElementById("loginPanel"),
  chatPanel: document.getElementById("chatPanel"),
  ticketsPanel: document.getElementById("ticketsPanel"),
  loginForm: document.getElementById("loginForm"),
  loginError: document.getElementById("loginError"),
  chatForm: document.getElementById("chatForm"),
  chatError: document.getElementById("chatError"),
  messageInput: document.getElementById("messageInput"),
  sendBtn: document.getElementById("sendBtn"),
  messages: document.getElementById("messages"),
  typing: document.getElementById("typing"),
  sessionInfo: document.getElementById("sessionInfo"),
  customerLabel: document.getElementById("customerLabel"),
  logoutBtn: document.getElementById("logoutBtn"),
  ticketsList: document.getElementById("ticketsList"),
  refreshTicketsBtn: document.getElementById("refreshTicketsBtn"),
  chatMeta: document.getElementById("chatMeta"),
};

function getSession() {
  return {
    token: localStorage.getItem("qb_token") || "",
    customerId: localStorage.getItem("qb_customer_id") || "",
    name: localStorage.getItem("qb_name") || "",
    chatId: localStorage.getItem("qb_chat_id") || "",
  };
}
function setSession({ token, customer_id, name }) {
  localStorage.setItem("qb_token", token);
  localStorage.setItem("qb_customer_id", customer_id);
  localStorage.setItem("qb_name", name || "");
  if (!localStorage.getItem("qb_chat_id")) localStorage.setItem("qb_chat_id", makeChatId());
}
function clearSession() {
  ["qb_token","qb_customer_id","qb_name","qb_chat_id"].forEach(k => localStorage.removeItem(k));
}
function makeChatId() {
  return (crypto.randomUUID ? crypto.randomUUID() : `chat-${Date.now()}-${Math.random().toString(16).slice(2)}`);
}
function escapeHtml(s) {
  return String(s ?? "").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
}

function showLoggedIn() {
  const s = getSession();
  const loggedIn = Boolean(s.token);
  els.loginPanel.classList.toggle("hidden", loggedIn);
  els.chatPanel.classList.toggle("hidden", !loggedIn);
  els.ticketsPanel.classList.toggle("hidden", !loggedIn);
  els.sessionInfo.classList.toggle("hidden", !loggedIn);
  els.customerLabel.textContent = loggedIn ? `${s.name} (${s.customerId})` : "";
  els.chatMeta.textContent = loggedIn ? `Chat ID: ${s.chatId}` : "";
}

function addMessage(role, text, { sources = [], ticket = null } = {}) {
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  const sourceHtml = sources && sources.length ? `<ul class="sources">${sources.map(s => `<li>${escapeHtml(s)}</li>`).join("")}</ul>` : "";
  const ticketHtml = ticket && ticket.ticket_id ? `<div class="ticket-badge">Ticket ${escapeHtml(ticket.ticket_id)} (${escapeHtml(ticket.status || "open")})</div>` : "";
  div.innerHTML = `<div>${escapeHtml(text).replaceAll("\n","<br>")}</div>${sourceHtml}${ticketHtml}`;
  els.messages.appendChild(div);
  els.messages.scrollTop = els.messages.scrollHeight;
}

async function api(path, options = {}) {
  const s = getSession();
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (s.token) headers.Authorization = `Bearer ${s.token}`;
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data && data.detail ? data.detail : `Request failed (${res.status})`;
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return data;
}

async function loadTickets() {
  els.ticketsList.innerHTML = `<p class="muted">Loading tickets...</p>`;
  try {
    const data = await api("/api/tickets");
    const tickets = data.tickets || [];
    if (!tickets.length) {
      els.ticketsList.innerHTML = `<p class="muted">No tickets yet.</p>`;
      return;
    }
    els.ticketsList.innerHTML = tickets.map(t => `
      <div class="ticket">
        <h3>${escapeHtml(t.ticket_id)} — ${escapeHtml(t.status)}</h3>
        <p><strong>Summary:</strong> ${escapeHtml(t.summary || "")}</p>
        <p><strong>Order:</strong> ${escapeHtml(t.order_id || "-")}</p>
        <p><strong>Staff reply:</strong> ${escapeHtml(t.staff_reply || "No reply yet.")}</p>
      </div>`).join("");
  } catch (err) {
    if (err.status === 401) {
      clearSession();
      showLoggedIn();
      els.loginError.textContent = err.message;
      return;
    }
    els.ticketsList.innerHTML = `<p class="error">${escapeHtml(err.message)}</p>`;
  }
}

els.loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  els.loginError.textContent = "";
  const customer_id = document.getElementById("customerId").value.trim();
  const last4 = document.getElementById("last4").value.trim();
  els.loginForm.querySelector("button").disabled = true;
  try {
    const data = await api("/api/login", { method: "POST", body: JSON.stringify({ customer_id, last4 }) });
    setSession(data);
    showLoggedIn();
    addMessage("assistant", `Hello ${data.name}. How can I help you today?`);
    await loadTickets();
  } catch (err) {
    els.loginError.textContent = err.message;
  } finally {
    els.loginForm.querySelector("button").disabled = false;
  }
});

els.chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  els.chatError.textContent = "";
  const message = els.messageInput.value.trim();
  if (!message) return;
  const s = getSession();
  addMessage("user", message);
  els.messageInput.value = "";
  els.sendBtn.disabled = true;
  els.typing.classList.remove("hidden");
  try {
    const data = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ chat_id: s.chatId, message }),
    });
    addMessage("assistant", data.reply || "", { sources: data.sources || [], ticket: data.ticket || null });
    await loadTickets();
  } catch (err) {
    els.chatError.textContent = err.message;
    if (err.status === 401) {
      clearSession();
      showLoggedIn();
    }
  } finally {
    els.sendBtn.disabled = false;
    els.typing.classList.add("hidden");
    els.messageInput.focus();
  }
});

els.logoutBtn.addEventListener("click", async () => {
  try { await api("/api/logout", { method: "POST" }); } catch {}
  clearSession();
  els.messages.innerHTML = "";
  els.ticketsList.innerHTML = "";
  showLoggedIn();
});

els.refreshTicketsBtn.addEventListener("click", loadTickets);

(function init() {
  if (!localStorage.getItem("qb_chat_id")) localStorage.setItem("qb_chat_id", makeChatId());
  showLoggedIn();
  if (getSession().token) {
    addMessage("assistant", "Welcome back. You can continue this chat.");
    loadTickets().catch(() => {});
  }
})();
