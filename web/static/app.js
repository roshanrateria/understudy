/* ── Understudy — Frontend Logic ── */
const $ = (sel) => document.querySelector(sel);
const chatLog      = $("#chatLog");
const chatForm     = $("#chatForm");
const chatInput    = $("#chatInput");
const sendBtn      = $("#sendBtn");
const startBtn     = $("#startBtn");
const endBtn       = $("#endBtn");
const nextTopicBtn = $("#nextTopicBtn");
const userSelect   = $("#userSelect");
const statusPill   = $("#statusPill");
const topicBadge   = $("#topicBadge");
const typingEl     = $("#typingIndicator");
const skillGraphEl = $("#skillGraph");
const docDebtEl    = $("#docDebt");
const radarCanvas  = $("#radarCanvas");
const skillLegend  = $("#skillLegend");
const sessionHistEl= $("#sessionHistory");
const archToggle   = $("#archToggle");
const archContent  = $("#archContent");
const archDiagram  = $("#archDiagram");
const citationModal= $("#citationModal");
const citationBody = $("#citationBody");
const citationClose= $("#citationClose");
const skillEmptyText= $("#skillEmptyText");

let sessionId    = null;
let currentUserId = null;

const USER_NAMES = { alex: "Alex", bailey: "Bailey" };

/* ── Helpers ── */

function addMessage(text, who, citedChunkIds) {
  const empty = chatLog.querySelector(".empty-state");
  if (empty) empty.remove();

  const div = document.createElement("div");
  div.className = `msg ${who}`;
  div.textContent = text;

  if (citedChunkIds && citedChunkIds.length) {
    const cite = document.createElement("span");
    cite.className = "cite";
    cite.innerHTML = `<span class="cite-dot"></span> grounded in: `;
    citedChunkIds.forEach((id, i) => {
      const link = document.createElement("a");
      link.className = "cite-link";
      link.href = "#";
      link.textContent = id;
      link.title = "Click to view source text";
      link.addEventListener("click", (e) => {
        e.preventDefault();
        showCitation(id);
      });
      cite.appendChild(link);
      if (i < citedChunkIds.length - 1) {
        cite.appendChild(document.createTextNode(", "));
      }
    });
    div.appendChild(cite);
  }

  const count = chatLog.querySelectorAll(".msg").length;
  div.style.animationDelay = `${Math.min(count * 30, 120)}ms`;

  chatLog.appendChild(div);
  requestAnimationFrame(() => {
    chatLog.scrollTop = chatLog.scrollHeight;
  });
}

function showTyping() {
  typingEl.style.display = "flex";
  chatLog.scrollTop = chatLog.scrollHeight;
}

function hideTyping() {
  typingEl.style.display = "none";
}

function setLive(isLive) {
  statusPill.textContent = isLive ? "live session" : "idle";
  statusPill.classList.toggle("live", isLive);
  chatInput.disabled  = !isLive;
  sendBtn.disabled    = !isLive;
  endBtn.disabled     = !isLive;
  startBtn.disabled   = isLive;
  userSelect.disabled = isLive;
  if (isLive) {
    chatInput.focus();
  }
}

function setTopicBadge(conceptId) {
  if (!conceptId) {
    topicBadge.style.display = "none";
    return;
  }
  const short = conceptId
    .split(".")
    .pop()
    .replace(/-/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
  topicBadge.textContent = short;
  topicBadge.style.display = "inline-block";
}

function formatLabel(conceptId) {
  return conceptId.split(".").pop().replace(/-/g, " ");
}

/* ── Citation Modal ── */

async function showCitation(chunkId) {
  citationModal.style.display = "flex";
  citationBody.innerHTML = `<div class="citation-loading"><span></span><span></span><span></span> Loading source…</div>`;
  try {
    const res = await fetch(`/api/chunks/${encodeURIComponent(chunkId)}`);
    if (!res.ok) throw new Error("Not found");
    const data = await res.json();
    citationBody.innerHTML = `
      <div class="citation-meta">
        <span class="citation-kind ${data.kind}">${data.kind}</span>
        <span class="citation-path" title="${data.source_path}">${data.source_path.split("/").pop()}</span>
        ${data.title ? `<span class="citation-title">${data.title}</span>` : ""}
      </div>
      <pre class="citation-text">${escapeHtml(data.text)}</pre>
    `;
  } catch {
    citationBody.innerHTML = `<p class="empty-text">Could not load chunk "${chunkId}".</p>`;
  }
}

function escapeHtml(str) {
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

citationClose.addEventListener("click", () => {
  citationModal.style.display = "none";
});
citationModal.querySelector(".citation-modal-backdrop").addEventListener("click", () => {
  citationModal.style.display = "none";
});

/* ── Radar Chart (Skill Graph) ── */

function drawRadarChart(entries) {
  if (!entries.length) {
    radarCanvas.style.display = "none";
    skillEmptyText.style.display = "block";
    skillLegend.innerHTML = "";
    return;
  }
  radarCanvas.style.display = "block";
  skillEmptyText.style.display = "none";

  const ctx = radarCanvas.getContext("2d");
  const W = radarCanvas.width;
  const H = radarCanvas.height;
  const cx = W / 2;
  const cy = H / 2;
  const R = Math.min(cx, cy) - 30;
  const n = entries.length;

  ctx.clearRect(0, 0, W, H);

  // Draw concentric rings
  for (let ring = 1; ring <= 4; ring++) {
    const r = (R * ring) / 4;
    ctx.beginPath();
    for (let i = 0; i <= n; i++) {
      const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
      const x = cx + r * Math.cos(angle);
      const y = cy + r * Math.sin(angle);
      i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    }
    ctx.closePath();
    ctx.strokeStyle = `rgba(255, 255, 255, ${ring === 4 ? 0.1 : 0.05})`;
    ctx.lineWidth = 1;
    ctx.stroke();

    // ring labels
    if (ring === 2 || ring === 4) {
      ctx.fillStyle = "rgba(139, 147, 161, 0.5)";
      ctx.font = "9px Inter, sans-serif";
      ctx.fillText(`${ring * 25}%`, cx + 3, cy - r + 10);
    }
  }

  // Draw axis lines
  for (let i = 0; i < n; i++) {
    const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + R * Math.cos(angle), cy + R * Math.sin(angle));
    ctx.strokeStyle = "rgba(255, 255, 255, 0.06)";
    ctx.lineWidth = 1;
    ctx.stroke();
  }

  // Draw labels
  ctx.font = "10px 'JetBrains Mono', monospace";
  for (let i = 0; i < n; i++) {
    const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
    const lx = cx + (R + 18) * Math.cos(angle);
    const ly = cy + (R + 18) * Math.sin(angle);
    const label = entries[i].label;
    ctx.fillStyle = "#8b93a1";
    ctx.textAlign = Math.abs(angle + Math.PI / 2) < 0.1 ? "center" :
                    Math.cos(angle) > 0.1 ? "left" :
                    Math.cos(angle) < -0.1 ? "right" : "center";
    ctx.textBaseline = Math.sin(angle) > 0.1 ? "top" : Math.sin(angle) < -0.1 ? "bottom" : "middle";
    // Truncate long labels
    const shortLabel = label.length > 12 ? label.slice(0, 11) + "…" : label;
    ctx.fillText(shortLabel, lx, ly);
  }

  // Draw data polygon (animated fill)
  ctx.beginPath();
  for (let i = 0; i <= n; i++) {
    const idx = i % n;
    const angle = (Math.PI * 2 * idx) / n - Math.PI / 2;
    const r = R * entries[idx].confidence;
    const x = cx + r * Math.cos(angle);
    const y = cy + r * Math.sin(angle);
    i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  }
  ctx.closePath();

  // Gradient fill
  const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, R);
  grad.addColorStop(0, "rgba(110, 231, 208, 0.25)");
  grad.addColorStop(1, "rgba(79, 143, 247, 0.15)");
  ctx.fillStyle = grad;
  ctx.fill();
  ctx.strokeStyle = "rgba(110, 231, 208, 0.6)";
  ctx.lineWidth = 2;
  ctx.stroke();

  // Draw data points
  for (let i = 0; i < n; i++) {
    const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
    const r = R * entries[i].confidence;
    const x = cx + r * Math.cos(angle);
    const y = cy + r * Math.sin(angle);
    const tier = entries[i].confidence < 0.4 ? "#ef6b6b" : entries[i].confidence < 0.7 ? "#f0b75a" : "#6ee7d0";

    // Glow
    ctx.beginPath();
    ctx.arc(x, y, 6, 0, Math.PI * 2);
    ctx.fillStyle = tier.replace(")", ", 0.3)").replace("rgb", "rgba");
    ctx.fill();

    // Dot
    ctx.beginPath();
    ctx.arc(x, y, 3, 0, Math.PI * 2);
    ctx.fillStyle = tier;
    ctx.fill();
  }

  // Build legend
  skillLegend.innerHTML = entries
    .map((e) => {
      const pct = Math.round(e.confidence * 100);
      const tier = e.confidence < 0.4 ? "low" : e.confidence < 0.7 ? "mid" : "high";
      return `<div class="legend-item"><span class="legend-dot ${tier}"></span><span class="legend-label">${e.label}</span><span class="legend-val ${tier}">${pct}%</span></div>`;
    })
    .join("");
}

/* ── Skill Graph Fetch ── */

async function refreshSkillGraph() {
  if (!currentUserId) return;
  try {
    const res = await fetch(`/api/users/${currentUserId}/skill-graph`);
    const graph = await res.json();
    const entries = Object.values(graph).map((n) => ({
      label: formatLabel(n.concept_id),
      confidence: n.confidence,
      concept_id: n.concept_id,
    }));
    drawRadarChart(entries);
  } catch { /* quiet */ }
}

/* ── Doc Debt ── */

async function refreshDocDebt() {
  try {
    const res = await fetch(`/api/org/doc-debt?min_exposures=2`);
    const report = await res.json();
    const entries = report.top_confused_concepts || [];
    if (!entries.length) {
      docDebtEl.innerHTML = `<p class="empty-text">No signal yet — needs 2+ people to hit the same concept.</p>`;
      return;
    }
    docDebtEl.innerHTML = entries
      .map((e, i) => {
        const label = formatLabel(e.concept_id);
        const pct = Math.round(e.score * 100);
        const action = e.suggested_action || "";
        const exposures = e.total_exposures || "?";
        const lowConf = e.low_confidence_count || "?";
        return `<div class="doc-debt-row" style="animation-delay:${i * 60}ms">
          <div class="debt-row-top">
            <span class="concept" title="${e.concept_id}">${label}</span>
            <div class="debt-badges">
              <span class="score-badge">${pct}% confused</span>
              <span class="people-count">${lowConf}/${exposures} struggled</span>
            </div>
          </div>
          ${action ? `<div class="debt-action"><svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M6 1v6M3.5 4.5L6 7l2.5-2.5M2 10h8" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>${action}</div>` : ""}
        </div>`;
      })
      .join("");
  } catch { /* quiet */ }
}

/* ── Session History ── */

async function refreshSessionHistory() {
  if (!currentUserId) return;
  try {
    const res = await fetch(`/api/users/${currentUserId}/sessions`);
    const sessions = await res.json();
    if (!sessions.length) {
      sessionHistEl.innerHTML = `<p class="empty-text">No past sessions yet.</p>`;
      return;
    }
    sessionHistEl.innerHTML = sessions.slice(0, 5)
      .map((s, i) => {
        const date = new Date(s.started_at);
        const timeStr = date.toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
        const topics = (s.topics_covered || []).map(formatLabel).join(", ") || "—";
        const turns = (s.transcript || []).length;
        return `<div class="history-row" style="animation-delay:${i * 60}ms">
          <div class="history-time">
            <svg width="10" height="10" viewBox="0 0 10 10" fill="none"><circle cx="5" cy="5" r="3" stroke="currentColor" stroke-width="1"/></svg>
            ${timeStr}
          </div>
          <div class="history-meta">
            <span class="history-topics" title="${(s.topics_covered || []).join(', ')}">${topics}</span>
            <span class="history-turns">${turns} turns</span>
          </div>
        </div>`;
      })
      .join("");
  } catch { /* quiet */ }
}

/* ── Architecture Panel ── */

let archLoaded = false;
archToggle.addEventListener("click", async () => {
  archContent.classList.toggle("collapsed");
  archToggle.querySelector(".arch-chevron").classList.toggle("open");
  if (!archLoaded) {
    archLoaded = true;
    try {
      const res = await fetch("/api/architecture");
      const data = await res.json();
      archDiagram.innerHTML = `
        <div class="arch-flow">
          ${data.agents.map((a, i) => `
            <div class="arch-agent" style="animation-delay:${i * 100}ms">
              <div class="arch-agent-name">${a.name}</div>
              <div class="arch-agent-role">${a.role}</div>
              <div class="arch-agent-detail">${a.detail}</div>
            </div>
            ${i < data.agents.length - 1 ? '<div class="arch-arrow"><svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M8 3v10M4 9l4 4 4-4" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg></div>' : ''}
          `).join('')}
        </div>
        <div class="arch-stack">
          ${data.stack.map(s => `<span class="arch-tech">${s}</span>`).join('')}
        </div>
      `;
    } catch {
      archDiagram.innerHTML = `<p class="empty-text">Could not load architecture info.</p>`;
    }
  }
});

/* ── Session Start ── */

startBtn.addEventListener("click", async () => {
  currentUserId = userSelect.value;
  chatLog.innerHTML = "";
  nextTopicBtn.style.display = "none";
  setTopicBadge(null);
  showTyping();

  try {
    const res = await fetch("/api/session/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        user_id: currentUserId,
        user_name: USER_NAMES[currentUserId],
      }),
    });
    const data = await res.json();
    hideTyping();
    sessionId = data.session_id;
    setTopicBadge(data.concept_id);
    addMessage(data.agent_message, "agent", data.cited_chunk_ids);
    setLive(true);
    refreshSkillGraph();
  } catch (err) {
    hideTyping();
    addMessage("⚠ Could not reach the server. Please try again.", "agent");
  }
});

/* ── Take a Turn ── */

chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = chatInput.value.trim();
  if (!text || !sessionId) return;
  addMessage(text, "user");
  chatInput.value = "";
  showTyping();

  try {
    const res = await fetch("/api/session/turn", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, user_utterance: text }),
    });
    const data = await res.json();
    hideTyping();
    addMessage(data.agent_message, "agent", data.cited_chunk_ids);
    nextTopicBtn.style.display = data.needs_next_topic ? "block" : "none";
    refreshSkillGraph();
  } catch (err) {
    hideTyping();
    addMessage("⚠ Error communicating with the server.", "agent");
  }
});

/* ── Next Topic ── */

nextTopicBtn.addEventListener("click", async () => {
  nextTopicBtn.style.display = "none";
  showTyping();

  try {
    const res = await fetch("/api/session/next-topic", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId }),
    });
    const data = await res.json();
    hideTyping();
    if (data.concept_id) setTopicBadge(data.concept_id);
    addMessage(data.agent_message, "agent", data.cited_chunk_ids);
  } catch (err) {
    hideTyping();
    addMessage("⚠ Could not fetch next topic.", "agent");
  }
});

/* ── End Session ── */

endBtn.addEventListener("click", async () => {
  try {
    await fetch("/api/session/end", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId }),
    });
  } catch { /* quiet */ }

  sessionId = null;
  setLive(false);
  setTopicBadge(null);
  nextTopicBtn.style.display = "none";
  addMessage("Session ended. Your skill graph has been updated.", "agent");
  refreshSkillGraph();
  refreshDocDebt();
  refreshSessionHistory();
});

/* ── User Switching ── */
userSelect.addEventListener("change", () => {
  currentUserId = userSelect.value;
  refreshSkillGraph();
  refreshSessionHistory();
});

/* ── Initial Load & Background Refresh ── */
currentUserId = userSelect.value;
refreshSkillGraph();
refreshDocDebt();
refreshSessionHistory();
setInterval(refreshDocDebt, 4000);
