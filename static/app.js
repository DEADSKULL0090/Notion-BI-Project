/**
 * Monday.com BI Agent — Frontend Application
 * Handles chat interaction, report generation, and UI state management.
 */

// ─── State ───────────────────────────────────────────────────────────────────
let conversationId = null;
let isProcessing = false;
let reportMarkdown = '';

// ─── DOM References ──────────────────────────────────────────────────────────
const chatContainer = document.getElementById('chatContainer');
const queryInput = document.getElementById('queryInput');
const sendBtn = document.getElementById('sendBtn');
const welcomeMessage = document.getElementById('welcomeMessage');
const reportModal = document.getElementById('reportModal');
const reportContent = document.getElementById('reportContent');
const statusIndicator = document.getElementById('statusIndicator');
const dataStats = document.getElementById('dataStats');

// ─── Initialize ──────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    checkHealth();
    queryInput.focus();
});

// ─── Health Check ────────────────────────────────────────────────────────────
async function checkHealth() {
    try {
        const res = await fetch('/health');
        const data = await res.json();

        const dot = statusIndicator.querySelector('.status-dot');
        const text = statusIndicator.querySelector('span');

        if (data.monday_connected) {
            dot.className = 'status-dot connected';
            text.textContent = 'Connected to Monday.com';
            dataStats.style.display = 'block';
            dataStats.innerHTML = `
                📋 ${data.deals_count} deals loaded<br>
                📦 ${data.work_orders_count} work orders loaded<br>
                ${data.last_data_refresh ? '🕐 Last refresh: ' + new Date(data.last_data_refresh).toLocaleTimeString() : ''}
            `;
        } else {
            dot.className = 'status-dot disconnected';
            text.textContent = 'Monday.com disconnected';
        }
    } catch (e) {
        const dot = statusIndicator.querySelector('.status-dot');
        const text = statusIndicator.querySelector('span');
        dot.className = 'status-dot disconnected';
        text.textContent = 'Server unreachable';
    }
}

// ─── Chat Functions ──────────────────────────────────────────────────────────
function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        sendQuery();
    }
}

function autoResize(el) {
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 120) + 'px';
}

function askQuery(text) {
    queryInput.value = text;
    sendQuery();
}

async function sendQuery() {
    const query = queryInput.value.trim();
    if (!query || isProcessing) return;

    isProcessing = true;
    sendBtn.disabled = true;
    queryInput.value = '';
    queryInput.style.height = 'auto';

    // Hide welcome message
    if (welcomeMessage) {
        welcomeMessage.style.display = 'none';
    }

    // Add user message
    addMessage('user', query);

    // Add thinking indicator
    const thinkingEl = addThinking();

    try {
        const res = await fetch('/api/query', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                query: query,
                conversation_id: conversationId
            })
        });

        if (!res.ok) {
            const errorData = await res.json().catch(() => ({ detail: 'Unknown error' }));
            throw new Error(errorData.detail || `HTTP ${res.status}`);
        }

        const data = await res.json();
        conversationId = data.conversation_id;

        // Remove thinking indicator
        thinkingEl.remove();

        // Add assistant message
        addMessage('assistant', data.answer, data.data_quality_notes, data.sources_used);

    } catch (error) {
        thinkingEl.remove();
        addMessage('assistant', `⚠️ **Error:** ${error.message}\n\nPlease check your configuration and try again.`);
    } finally {
        isProcessing = false;
        sendBtn.disabled = false;
        queryInput.focus();
    }
}

function addMessage(role, content, qualityNotes = [], sources = []) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `message ${role}`;

    const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const avatarClass = role === 'user' ? 'user-avatar' : 'bot-avatar';
    const avatarEmoji = role === 'user' ? '👤' : '🤖';
    const senderName = role === 'user' ? 'You' : 'BI Agent';

    let html = `
        <div class="message-header">
            <div class="message-avatar ${avatarClass}">${avatarEmoji}</div>
            <span class="message-sender">${senderName}</span>
            <span class="message-time">${now}</span>
        </div>
        <div class="message-body">${role === 'user' ? escapeHtml(content) : renderMarkdown(content)}</div>
    `;

    // Add sources
    if (sources && sources.length > 0) {
        html += '<div class="sources-bar">';
        sources.forEach(s => {
            html += `<span class="source-badge">${escapeHtml(s)}</span>`;
        });
        html += '</div>';
    }

    // Add data quality notes
    if (qualityNotes && qualityNotes.length > 0) {
        html += '<div class="data-quality-bar">';
        qualityNotes.forEach(note => {
            html += `<span class="dq-badge ${note.severity}">⚠ ${escapeHtml(note.issue)}</span>`;
        });
        html += '</div>';
    }

    msgDiv.innerHTML = html;
    chatContainer.appendChild(msgDiv);
    scrollToBottom();
}

function addThinking() {
    const div = document.createElement('div');
    div.className = 'message assistant';
    div.innerHTML = `
        <div class="message-header">
            <div class="message-avatar bot-avatar">🤖</div>
            <span class="message-sender">BI Agent</span>
            <span class="message-time">thinking...</span>
        </div>
        <div class="thinking">
            <div class="thinking-dot"></div>
            <div class="thinking-dot"></div>
            <div class="thinking-dot"></div>
        </div>
    `;
    chatContainer.appendChild(div);
    scrollToBottom();
    return div;
}

function scrollToBottom() {
    requestAnimationFrame(() => {
        chatContainer.scrollTop = chatContainer.scrollHeight;
    });
}

// ─── Report Generation ──────────────────────────────────────────────────────
async function generateReport() {
    const btn = document.getElementById('reportBtn');
    btn.disabled = true;
    btn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg> Generating...`;

    try {
        const res = await fetch('/api/report', { method: 'POST' });

        if (!res.ok) {
            const errorData = await res.json().catch(() => ({ detail: 'Unknown error' }));
            throw new Error(errorData.detail || `HTTP ${res.status}`);
        }

        const data = await res.json();
        reportMarkdown = data.markdown_content;

        reportContent.innerHTML = renderMarkdown(reportMarkdown);
        reportModal.style.display = 'flex';

    } catch (error) {
        alert('Failed to generate report: ' + error.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/></svg> Leadership Report`;
    }
}

function closeReportModal() {
    reportModal.style.display = 'none';
}

function copyReport() {
    navigator.clipboard.writeText(reportMarkdown).then(() => {
        const btn = document.querySelector('.modal-actions .btn-secondary');
        const original = btn.innerHTML;
        btn.innerHTML = '✓ Copied!';
        setTimeout(() => { btn.innerHTML = original; }, 2000);
    });
}

function downloadReport() {
    const blob = new Blob([reportMarkdown], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `leadership-report-${new Date().toISOString().split('T')[0]}.md`;
    a.click();
    URL.revokeObjectURL(url);
}

// ─── Data Refresh ────────────────────────────────────────────────────────────
async function refreshData() {
    const btn = document.getElementById('refreshBtn');
    btn.disabled = true;

    try {
        await fetch('/api/refresh', { method: 'POST' });
        await checkHealth();
    } catch (error) {
        console.error('Refresh failed:', error);
    } finally {
        btn.disabled = false;
    }
}

// ─── Sidebar Toggle (Mobile) ────────────────────────────────────────────────
function toggleSidebar() {
    const sidebar = document.getElementById('sidebar');
    sidebar.classList.toggle('open');
}

// Close sidebar when clicking outside on mobile
document.addEventListener('click', (e) => {
    const sidebar = document.getElementById('sidebar');
    if (sidebar.classList.contains('open') && !sidebar.contains(e.target) && !e.target.closest('.hamburger')) {
        sidebar.classList.remove('open');
    }
});

// ─── Report modal close on backdrop click ────────────────────────────────────
reportModal.addEventListener('click', (e) => {
    if (e.target === reportModal) {
        closeReportModal();
    }
});

// ─── Escape key to close modal ───────────────────────────────────────────────
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && reportModal.style.display !== 'none') {
        closeReportModal();
    }
});

// ─── Utility Functions ──────────────────────────────────────────────────────
function renderMarkdown(text) {
    if (typeof marked !== 'undefined') {
        marked.setOptions({
            breaks: true,
            gfm: true,
            headerIds: false,
            mangle: false
        });
        return marked.parse(text);
    }
    // Fallback: simple HTML conversion
    return text
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/\n/g, '<br>')
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>');
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
