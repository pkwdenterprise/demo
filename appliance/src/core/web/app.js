"use strict";
const $ = (id) => document.getElementById(id);
let me, session;

// Builds elements with text only, so nothing from Workday or ServiceNow can become markup.
function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) k.startsWith("on") ? node.addEventListener(k.slice(2), v) : v != null && node.setAttribute(k, v);
  node.append(...children.flat().filter((c) => c != null && c !== false));
  return node;
}
async function api(path, body) {
  const reply = await fetch("/api" + path, { method: body ? "POST" : "GET", headers: { "X-Demo-User": me, "Content-Type": "application/json" }, body: body && JSON.stringify(body) });
  const data = await reply.json().catch(() => ({}));
  if (!reply.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong.");
  return data;
}
let timer;
function toast(text) { $("toast").textContent = text; clearTimeout(timer); timer = setTimeout(() => ($("toast").textContent = ""), 5000); }
function act(label, run, main) {
  return h("button", { class: main ? "main" : null, onclick: async (e) => {
    e.target.disabled = true;
    try { toast((await run()) || "Done."); } catch (err) { toast(err.message); }
    show();
  } }, label);
}
const KIND = { joiner: "Joiner", mover: "Mover", leaver: "Leaver", overdue: "Contract ended" };
const STATE = { waiting: ["Needs approval", "warn"], ready: ["Approved, not sent yet", "warn"], sent: ["Ticket open", ""], not_done: ["Not done", "bad"], stuck: ["Needs attention", "bad"], done: ["Done", "good"], rejected: ["Rejected", ""] };
const STATUS = { open: ["In progress", ""], asking: ["Waiting for the manager", "warn"], done: ["Complete", "good"], closed: ["Closed", ""] };
const SAID = { fact: "Fact", inference: "Finding", recommendation: "Next", unresolved: "Open question" };
const tag = ([text, tone]) => h("span", { class: "tag " + tone }, text);
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

const pages = {
  async cases() {
    const cases = await api("/cases"), can = session.can.includes("cases.check"), last = session.last_check;
    return [
      h("div", { class: "row between" }, h("div", {}, h("h1", {}, "Cases"), h("p", { class: "soft" }, "People joining, moving or leaving, found by comparing Workday with the last check.")),
        can && h("div", { class: "row" }, act("Check now", async () => { const r = await api("/check", {}); return r.problems[0] || `Checked. ${plural(r.opened.length, "new case")}.`; }, true), act("Start the demo again", () => api("/reset", {}).then(() => "")))),
      last && last.problems.length ? h("div", { class: "panel bad" }, last.problems.map((p) => h("p", {}, p))) : null,
      cases.length ? cases.map((c) => h("a", { class: "panel case", href: "#case/" + c.id },
        h("div", { class: "row" }, h("h2", {}, c.worker.name), h("span", { class: "tag" }, KIND[c.kind]), tag(STATUS[c.status]), c.at_risk && tag(["At risk", "bad"]),
          (c.can_answer || c.steps.some((s) => s.can_decide)) && tag(["Needs you", "warn"])),
        h("span", { class: "soft" }, `${c.worker.title}, ${c.worker.department}. ${plural(c.steps.filter((s) => s.state === "done").length, "step")} of ${c.steps.length} done.`)))
        : h("div", { class: "panel soft" }, "No cases you can see."),
    ];
  },
  async case(id) {
    const c = await api("/cases/" + id), x = c.explanation;
    const evidence = Object.fromEntries(x.evidence.map((e) => [e.id, e]));
    return [
      h("a", { href: "#cases" }, "All cases"),
      h("div", { class: "row" }, h("h1", {}, c.worker.name), h("span", { class: "tag" }, KIND[c.kind]), tag(STATUS[c.status]), c.at_risk && tag(["At risk", "bad"])),
      h("p", { class: "soft" }, `${c.worker.title}, ${c.worker.department}. Manager: ${c.manager || "none"}.`),
      c.can_answer && h("div", { class: "panel warn" }, h("h2", {}, `Has ${c.worker.name} left?`), h("p", {}, `The contract ended on ${c.due} and Workday has no leaving date.`),
        h("div", { class: "row" }, act("Yes, they have left", () => api(`/cases/${id}/answer`, { has_left: true }).then(() => "Recorded. The closures now need approval."), true), act("No, still working here", () => api(`/cases/${id}/answer`, { has_left: false }).then(() => "Recorded.")))),
      h("section", { class: "panel" }, h("h2", {}, "What is going on"),
        h("ul", {}, x.statements.map((s) => h("li", { class: "said" }, h("span", { class: "tag" }, SAID[s.kind]), " ", s.text,
          h("details", { class: "small soft" }, h("summary", {}, "Evidence"), s.cites.map((i) => h("div", {}, `${evidence[i].source}: ${evidence[i].summary}. `, Object.entries(evidence[i].data).filter(([, v]) => v).map(([k, v]) => `${k.replaceAll("_", " ")}: ${v}`).join(", "))))))),
        h("p", { class: "small soft" }, x.engine === "rules" ? "Written by fixed rules." : `Worded by ${x.engine}. Every statement cites a record.`, x.note ? " " + x.note : "")),
      h("section", { class: "panel" }, h("h2", {}, "Steps"), c.steps.length ? h("ul", {}, c.steps.map((s) => h("li", { class: "step" },
        h("div", { class: "row between" }, h("div", { class: "row" }, h("span", {}, s.title), tag(STATE[s.state])),
          s.can_decide && h("div", { class: "row" }, act("Approve", () => api("/approvals/" + s.approval_id, { approve: true }).then(() => "Approved."), true), act("Reject", () => api("/approvals/" + s.approval_id, { approve: false }).then(() => "Rejected.")))),
        h("div", { class: "small soft" }, [s.ticket, s.approver && (s.state === "waiting" ? `Waiting for ${s.approver}.` : `Decided by ${s.approver}.`), s.detail].filter(Boolean).join(" · "))))) : h("p", { class: "soft" }, "Nothing yet."),
        c.note && h("p", { class: "small" }, c.note)),
    ];
  },
  async rules() {
    const checks = await api("/checks"), f = session.fields, n = session.connections;
    return [h("h1", {}, "Ground rules"), h("p", { class: "soft" }, "Tested from inside the core each time this page opens."),
      h("div", { class: "panel" }, h("ul", {}, checks.map((c) => h("li", { class: "step" }, h("div", { class: "row" }, tag(c.ok ? ["Holds", "good"] : ["Broken", "bad"]), h("span", {}, c.title)), h("div", { class: "small soft" }, c.detail))))),
      n && h("div", { class: "panel" }, h("h2", {}, "Connections"), h("p", {}, `Workday: ${n.workday}, tenant ${n.tenant}. ServiceNow: ${n.servicenow}. Both only through the gateway.`)),
      f && h("div", { class: "panel" }, h("h2", {}, "Fields from Workday"), h("p", {}, `Stored: ${f.kept.join(", ")}.`), h("p", {}, `Dropped at the gateway: ${f.dropped.join(", ") || "none"}. Pay is never requested.`))];
  },
  async log() {
    const { verified, entries } = await api("/log");
    return [h("div", { class: "row" }, h("h1", {}, "Log"), tag(verified.ok ? ["Unchanged", "good"] : [`Changed at entry ${verified.broken_at}`, "bad"])), h("p", { class: "soft" }, "Every decision, ticket and refusal. Each entry is linked to the one before."),
      h("div", { class: "panel" }, h("table", {}, h("tr", {}, ["Time (UTC)", "Who", "What", "Result", "Detail"].map((t) => h("th", {}, t))),
        entries.map((r) => h("tr", {}, [r.at.slice(0, 19).replace("T", " "), r.actor, r.action, r.outcome, r.detail === "{}" ? "" : r.detail].map((t) => h("td", {}, t))))))];
  },
};
// ---- chat ----
let source = "workday", talk = [], asking = false;
const SOURCES = { workday: "Workday", servicenow: "ServiceNow" };
async function ask(text, body) {
  if (asking) return;
  const entry = { person: me, source, text }, started = me;
  asking = true; talk.push(entry); drawChat();
  try { entry.reply = await api("/chat", { source, ...body }); } catch (err) { entry.reply = { answer: err.message, rows: [] }; }
  asking = false;
  if (started === me) drawChat(true);
}
function drawChat(focus) {
  const box = $("chat"), chat = session && session.can.includes("chat.ask") && session.chat;
  box.hidden = !chat;
  if (!chat) return;
  const draft = box.querySelector("input")?.value || "";
  const log = h("div", { id: "talk", role: "log", tabindex: "0", "aria-label": "Answers" }, talk.length ? talk.map((t) => [
    h("p", { class: "asked" }, t.text, " ", h("span", { class: "tag" }, SOURCES[t.source])),
    t.reply ? [h("p", {}, t.reply.answer), t.reply.rows.map((r) => h("div", { class: "found" }, r.case ? h("a", { href: "#case/" + r.case }, r.title) : r.title, h("div", { class: "small soft" }, r.detail || ""))),
      t.reply.lookup && h("p", { class: "small soft" }, `Looked up in ${SOURCES[t.source]}: ${t.reply.lookup}.`)] : h("p", { class: "soft" }, "Looking it up. The first question can take a few minutes while the model loads.")]).flat(3)
    : h("p", { class: "soft" }, "Ask about people in Workday, or about access and the appliance's tickets in ServiceNow. The chat can only look things up."));
  const input = h("input", { "aria-label": "Your question", maxlength: "300", placeholder: chat.model ? `Ask ${SOURCES[source]}` : "Start with --chat to type questions", ...(chat.model ? {} : { disabled: "" }) });
  input.value = draft;
  box.replaceChildren(h("div", { class: "row between" }, h("h2", {}, "Ask"), h("div", { class: "row" }, Object.entries(SOURCES).map(([k, label]) => h("button", { "aria-pressed": String(k === source), onclick: () => { source = k; drawChat(); } }, label)))),
    log, h("div", { class: "row" }, chat.suggestions[source].map((s, i) => h("button", { class: "small", onclick: () => ask(s, { suggestion: i }) }, s))),
    h("form", { onsubmit: (e) => { e.preventDefault(); const text = input.value.trim(); if (!text || asking) return; input.value = ""; ask(text, { question: text }); } }, input, h("button", { class: "main", ...(chat.model ? {} : { disabled: "" }) }, "Ask")),
    h("p", { class: "small soft" }, chat.model ? `${chat.model} runs inside the appliance. It only picks the lookup.` : "The suggestions work without a model."));
  log.scrollTop = log.scrollHeight;
  if (focus && chat.model) input.focus();
}
let turn = 0;
async function show() {
  const mine = ++turn, [name, id] = (location.hash.slice(1) || "cases").split("/");
  let content;
  try {
    session = await api("/session");
    content = await (Object.hasOwn(pages, name) ? pages[name] : pages.cases)(id);
  } catch (err) { content = [h("div", { class: "panel" }, err.message)]; }
  if (mine !== turn) return;
  const links = [["cases", "Cases", "cases.view"], ["rules", "Ground rules", "checks.view"], ["log", "Log", "audit.view"]].filter(([, , need]) => session && session.can.includes(need));
  $("nav").replaceChildren(...links.map(([k, label]) => h("a", { href: "#" + k, "aria-current": k === name || (k === "cases" && name === "case") ? "page" : null }, label)));
  if ($("chat").hidden || !$("chat").contains(document.activeElement)) drawChat();
  $("main").replaceChildren(...content.flat(2).filter(Boolean));
}
(async () => {
  const people = await (await fetch("/api/people")).json();
  me = sessionStorage.getItem("who") || people[0].id;
  $("who").append(...people.map((p) => h("option", { value: p.id }, `${p.name}, ${p.title}`)));
  $("who").value = me;
  $("who").addEventListener("change", (e) => { me = e.target.value; talk = []; $("chat").hidden = true; $("chat").replaceChildren(); $("main").replaceChildren(); sessionStorage.setItem("who", me); location.hash === "#cases" ? show() : (location.hash = "#cases"); });
  addEventListener("hashchange", () => { show(); $("main").focus(); });
  show();
})();
