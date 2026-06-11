/* Subtex trace viewer — vanilla JS, no build step.
 * Loads ./traces/<cycle>-human/events.jsonl and ./traces/<cycle>-agent/events.jsonl,
 * renders both as parallel reels with decisions emphasized.
 */

const form = document.getElementById("lookup");
const cycleInput = document.getElementById("cycle");
const reels = document.getElementById("reels");
const placeholder = document.getElementById("placeholder");
const glance = document.getElementById("ataglance");

form.addEventListener("submit", (e) => {
  e.preventDefault();
  load(cycleInput.value.trim());
});

// Auto-load on first visit
window.addEventListener("DOMContentLoaded", () => {
  if (cycleInput.value.trim()) load(cycleInput.value.trim());
});

async function fetchJSONL(url) {
  const resp = await fetch(url, { cache: "no-store" });
  if (!resp.ok) throw new Error(`${resp.status} ${url}`);
  const text = await resp.text();
  return text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => {
      try {
        return JSON.parse(l);
      } catch {
        return null;
      }
    })
    .filter(Boolean);
}

async function fetchJSON(url) {
  const resp = await fetch(url, { cache: "no-store" });
  if (!resp.ok) return null;
  try {
    return await resp.json();
  } catch {
    return null;
  }
}

async function load(cycle) {
  reels.innerHTML = '<div class="reels__placeholder">loading…</div>';
  if (placeholder) placeholder.remove();

  const humanId = `${cycle}-human`;
  const agentId = `${cycle}-agent`;

  const [human, agent, kalibr] = await Promise.all([
    fetchJSONL(`../traces/${humanId}/events.jsonl`).catch((e) => ({ _err: e.message })),
    fetchJSONL(`../traces/${agentId}/events.jsonl`).catch((e) => ({ _err: e.message })),
    fetchJSON(`../traces/${agentId}/kalibr_trace.json`),
  ]);

  reels.innerHTML = "";
  if (Array.isArray(human)) {
    reels.appendChild(renderReel({ id: humanId, role: "human", events: human }));
  } else {
    reels.appendChild(renderError(humanId, "human", human?._err));
  }
  reels.appendChild(divider());
  if (Array.isArray(agent)) {
    reels.appendChild(renderReel({ id: agentId, role: "agent", events: agent, kalibr }));
  } else {
    reels.appendChild(renderError(agentId, "agent", agent?._err));
  }

  updateAtAGlance(cycle, human, agent);
}

function updateAtAGlance(cycle, human, agent) {
  glance.hidden = false;
  document.getElementById("g-trace").textContent = cycle;
  const hN = Array.isArray(human) ? human.length : 0;
  const aN = Array.isArray(agent) ? agent.length : 0;
  document.getElementById("g-human-n").textContent = hN;
  document.getElementById("g-agent-n").textContent = aN;
  const decisions = [...(Array.isArray(human) ? human : []), ...(Array.isArray(agent) ? agent : [])]
    .filter((e) => e.kind === "decision");
  document.getElementById("g-decisions").textContent = decisions.length;
  const rejected = decisions.reduce(
    (acc, d) => acc + (d.rejected || []).filter((r) => (r.why || "").trim()).length,
    0
  );
  document.getElementById("g-rejected").textContent = rejected;
}

function divider() {
  const d = document.createElement("div");
  d.className = "reels__rule";
  return d;
}

function renderError(id, role, msg) {
  const div = document.createElement("div");
  div.className = "note-bad";
  div.innerHTML = `<strong>${role} reel missing.</strong>  Couldn't load <code>../traces/${id}/events.jsonl</code>${
    msg ? ` — ${msg}` : ""
  }. Run the ${role} workflow first, then reload.`;
  return div;
}

function renderReel({ id, role, events, kalibr }) {
  const section = document.createElement("section");
  section.className = "reel";

  const head = document.createElement("div");
  head.className = "reel__head";
  head.innerHTML = `
    <div>
      <h2 class="reel__title">${role[0].toUpperCase() + role.slice(1)}<span class="reel__role">  ·  reel</span></h2>
    </div>
    <span class="reel__id">${id}</span>
  `;
  section.appendChild(head);

  events.forEach((e, i) => {
    section.appendChild(renderEvent(e, i));
  });

  if (role === "agent" && kalibr) {
    section.appendChild(renderKalibr(kalibr));
  }

  return section;
}

function fmtTime(iso) {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString([], {
      hour12: false,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso;
  }
}

function escapeHtml(s) {
  if (s == null) return "";
  return String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function colorDiff(diff) {
  if (!diff) return "";
  return diff
    .split("\n")
    .map((line) => {
      const safe = escapeHtml(line);
      if (line.startsWith("@@")) return `<span class="hunk">${safe}</span>`;
      if (line.startsWith("+++") || line.startsWith("---")) return `<span class="hunk">${safe}</span>`;
      if (line.startsWith("+")) return `<span class="add">${safe}</span>`;
      if (line.startsWith("-")) return `<span class="del">${safe}</span>`;
      return safe;
    })
    .join("\n");
}

function renderEvent(e, i) {
  const wrap = document.createElement("article");
  wrap.className = `event k-${e.kind}`;
  wrap.style.animationDelay = `${Math.min(i * 30, 600)}ms`;

  const row = document.createElement("div");
  row.className = "event__row";
  row.innerHTML = `
    <span class="event__ts">${fmtTime(e.ts)}</span>
    <span class="event__chip">${e.kind.replace(/_/g, " ")}</span>
  `;
  wrap.appendChild(row);

  const title = document.createElement("h3");
  title.className = "event__title";
  title.innerHTML = titleFor(e);
  wrap.appendChild(title);

  const body = document.createElement("div");
  body.className = "event__body";
  body.innerHTML = bodyFor(e);
  if (body.innerHTML.trim()) wrap.appendChild(body);

  return wrap;
}

function titleFor(e) {
  switch (e.kind) {
    case "trace_start":
      return `Reel opens · <em>${escapeHtml(e.name)}</em>`;
    case "trace_end":
      return e.success ? "Reel closes · success" : "Reel closes · marked failure";
    case "tool_call":
      return `Tool · <code>${escapeHtml(e.tool)}</code>`;
    case "doc_watch_started":
      return `Watching <code>${escapeHtml(e.path)}</code>`;
    case "doc_snapshot":
      return `Document v${e.version} · <code>${escapeHtml(e.path)}</code>`;
    case "decision":
      return e.source === "agent"
        ? `Agent picked ${(e.picked || []).length} of ${(e.considered || []).length}`
        : `Human picked ${(e.picked || []).length} of ${(e.considered || []).length}`;
    case "llm_stub_used":
      return "LLM stubbed";
    case "kalibr_export_failed":
      return "Kalibr export failed";
    default:
      return escapeHtml(e.kind);
  }
}

function bodyFor(e) {
  switch (e.kind) {
    case "tool_call": {
      const inputJson = JSON.stringify(e.input || {}, null, 2);
      const summary = e.output_summary
        ? `<div style="margin-top:6px"><strong>returned</strong> ${escapeHtml(
            JSON.stringify(e.output_summary)
          )}</div>`
        : "";
      return `<div><em>input</em></div><pre>${escapeHtml(inputJson)}</pre>${summary}`;
    }
    case "doc_snapshot": {
      const head = `<div><em>${e.char_count ?? "?"} chars</em> · snapshot saved as <code>${escapeHtml(
        e.snapshot || ""
      )}</code></div>`;
      return `${head}<pre>${colorDiff(e.diff || "")}</pre>`;
    }
    case "decision": {
      const picks = (e.picked || []).map((p) => `<li>${escapeHtml(p)}</li>`).join("");
      const rejected = (e.rejected || [])
        .map(
          (r) =>
            `<li><span class="item">${escapeHtml(r.item)}</span><span class="why">${escapeHtml(
              r.why || "(no reason given)"
            )}</span></li>`
        )
        .join("");
      const ctx = e.context
        ? `<div style="margin-bottom:8px"><em>context</em> — ${escapeHtml(e.context)}</div>`
        : "";
      const model = e.model
        ? `<div style="font-family:'JetBrains Mono',monospace;font-size:11px;color:var(--ink-faint);margin-top:8px;letter-spacing:0.06em">model · ${escapeHtml(
            e.model
          )}</div>`
        : "";
      return `
        ${ctx}
        <ul class="picks">${picks}</ul>
        <div class="rejected">
          <div class="rejected__label">why the rest were rejected</div>
          <ul>${rejected}</ul>
        </div>
        ${model}
      `;
    }
    case "trace_start": {
      const k = `<div>started <code>${escapeHtml(e.started_at)}</code> · run by <strong>${escapeHtml(
        e.run_by
      )}</strong></div>`;
      return k;
    }
    case "trace_end":
      return e.summary ? `<pre>${escapeHtml(JSON.stringify(e.summary, null, 2))}</pre>` : "";
    case "llm_stub_used":
      return `<div><em>${escapeHtml(e.reason || "")}</em></div>`;
    case "kalibr_export_failed":
      return `<div><em>${escapeHtml(e.error || "")}</em></div>`;
    default:
      return "";
  }
}

function renderKalibr(kalibr) {
  const wrap = document.createElement("div");
  wrap.className = "kalibr-block";
  const synthesized = kalibr.source === "synthesized";
  wrap.innerHTML = `
    <h3>Kalibr sidecar ${synthesized ? "<em style='font-family:Fraunces;font-style:italic;font-size:13px;color:var(--ink-faint)'>(synthesized from stub)</em>" : ""}</h3>
    <div class="meta">${kalibr.span_count} span${kalibr.span_count === 1 ? "" : "s"} · source: ${escapeHtml(kalibr.source)}</div>
    <pre>${escapeHtml(JSON.stringify(kalibr.spans || [], null, 2))}</pre>
  `;
  return wrap;
}
