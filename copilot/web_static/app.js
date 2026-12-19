const messagesEl = document.getElementById('messages');
const composer = document.getElementById('composer');
const input = document.getElementById('messageInput');
const sendBtn = document.getElementById('sendBtn');
const newChatBtn = document.getElementById('newChatBtn');
const approvalCard = document.getElementById('approvalCard');
const approvalTitle = document.getElementById('approvalTitle');
const approvalDesc = document.getElementById('approvalDesc');
const approvalReason = document.getElementById('approvalReason');
const approveBtn = document.getElementById('approveBtn');
const rejectBtn = document.getElementById('rejectBtn');

let sessionId = null;
let pendingApproval = null;
let busy = false;

function esc(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function scrollToBottom() {
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function addMessage(role, text, toolSteps = []) {
  const wrap = document.createElement('div');
  wrap.className = `message ${role}`;
  const avatar = document.createElement('div');
  avatar.className = 'avatar';
  avatar.textContent = role === 'user' ? 'You' : 'AI';

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  const label = document.createElement('div');
  label.className = 'bubble-label';
  label.textContent = role === 'user' ? 'Customer' : 'QuickBasket Copilot';
  const body = document.createElement('div');
  body.className = 'bubble-text';
  body.textContent = text;
  bubble.appendChild(label);
  bubble.appendChild(body);

  if (role === 'assistant' && toolSteps && toolSteps.length) {
    const meta = document.createElement('div');
    meta.className = 'meta';
    toolSteps.forEach(step => {
      const chip = document.createElement('span');
      chip.className = 'tool-chip';
      const args = JSON.stringify(step.args || {});
      chip.innerHTML = `<span>${esc(step.name)}</span><code>${esc(args)}</code>`;
      meta.appendChild(chip);
    });
    bubble.appendChild(meta);
  }

  wrap.appendChild(avatar);
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  scrollToBottom();
}

function setBusy(value) {
  busy = value;
  sendBtn.disabled = value;
  newChatBtn.disabled = value;
  approveBtn.disabled = value || !pendingApproval;
  rejectBtn.disabled = value || !pendingApproval;
  input.disabled = value;
}

function showApproval(pending) {
  pendingApproval = pending;
  if (!pending) {
    approvalCard.classList.add('hidden');
    approvalReason.value = '';
    approveBtn.disabled = busy;
    rejectBtn.disabled = busy;
    return;
  }
  approvalTitle.textContent = `Approve ${pending.tool}?`;
  approvalDesc.textContent = `${pending.description || 'A sensitive action needs staff review.'} Args: ${JSON.stringify(pending.args || {})}`;
  approvalCard.classList.remove('hidden');
  approveBtn.disabled = busy;
  rejectBtn.disabled = busy;
}

async function postJSON(url, payload) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || 'Request failed.');
  }
  return data;
}

function handleResponse(data) {
  sessionId = data.session_id || sessionId;
  if (data.pending_approval) {
    showApproval(data.pending_approval);
    addMessage('assistant', 'This refund action needs staff approval. Please review the details below and choose approve or reject.', data.tool_steps || []);
    return;
  }
  showApproval(null);
  addMessage('assistant', data.reply || 'Sorry, I could not produce a reply.', data.tool_steps || []);
}

async function sendMessage() {
  const text = input.value.trim();
  if (!text || busy || pendingApproval) return;
  addMessage('user', text);
  input.value = '';
  input.style.height = 'auto';
  setBusy(true);
  try {
    const data = await postJSON('/api/chat', { session_id: sessionId, message: text });
    handleResponse(data);
  } catch (err) {
    addMessage('assistant', `Sorry, something went wrong. ${err.message || 'Please try again.'}`);
  } finally {
    setBusy(false);
    input.focus();
  }
}

async function sendApproval(decision) {
  if (!pendingApproval || busy) return;
  const reason = approvalReason.value.trim();
  if (decision === 'reject' && !reason) {
    approvalReason.focus();
    approvalReason.placeholder = 'Please add a reason before rejecting...';
    return;
  }
  setBusy(true);
  try {
    const data = await postJSON('/api/approval', {
      session_id: sessionId,
      decision,
      reason
    });
    handleResponse(data);
  } catch (err) {
    addMessage('assistant', `Sorry, something went wrong. ${err.message || 'Please try again.'}`);
  } finally {
    setBusy(false);
  }
}

async function newChat() {
  if (busy) return;
  setBusy(true);
  try {
    const data = await postJSON('/api/new', { session_id: sessionId });
    sessionId = data.session_id;
    messagesEl.innerHTML = '';
    showApproval(null);
    addMessage('assistant', 'New chat started. I can help with QuickBasket orders, products, delivery, and refunds.');
  } catch (err) {
    addMessage('assistant', `Sorry, could not start a new chat. ${err.message || ''}`);
  } finally {
    setBusy(false);
    input.focus();
  }
}

composer.addEventListener('submit', (e) => { e.preventDefault(); sendMessage(); });
input.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});
input.addEventListener('input', () => {
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight, 160) + 'px';
});
newChatBtn.addEventListener('click', newChat);
approveBtn.addEventListener('click', () => sendApproval('approve'));
rejectBtn.addEventListener('click', () => sendApproval('reject'));
document.querySelectorAll('.suggestion').forEach(btn => {
  btn.addEventListener('click', () => {
    input.value = btn.dataset.text || '';
    input.focus();
    input.dispatchEvent(new Event('input'));
  });
});
