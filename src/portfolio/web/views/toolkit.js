import { act, api, badge, can, download, h, head, notice, panel, state, table, toast } from "../lib.js";

const TONE = { pending: ["Waiting", "warn"], done: ["Approved", "good"], rejected: ["Rejected", ""], failed: ["Failed", "bad"], running: ["Running", "warn"] };
const when = (t) => t ? new Date(t).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "";
const again = () => document.dispatchEvent(new Event("rerender"));

export async function approvals() {
  const items = await api("/approvals");
  const card = (a) => h("section", { class: "panel" },
    h("div", { class: "row between" }, h("h2", {}, a.title), badge(...TONE[a.status])),
    h("p", { class: "small soft" }, `${a.id}, requested by ${a.requested_by_name} on ${when(a.requested_at)}`, a.decided_by_name && `. Decided by ${a.decided_by_name}`),
    a.kind === "correction_plan" && h("div", { class: "gap" }, table([{ label: "Worker", get: (x) => x.name }, { label: "System", get: (x) => x.system }, { label: "Change", get: (x) => x.fix.action }, { label: "From", get: (x) => x.fix.from }, { label: "To", get: (x) => x.fix.to }], a.payload.items)),
    a.kind === "security_change" && h("p", { class: "gap" }, `Opens ${a.payload.new_records} more records.`),
    a.result && h("div", { class: "gap" }, notice(a.result.message, a.status === "failed" ? "bad" : "")),
    a.can_decide && h("div", { class: "row gap" }, h("button", { class: "primary", onclick: act(async () => { await api("/approvals/" + a.id, { approve: true }); again(); }) }, "Approve"),
      h("button", { onclick: act(async () => { await api("/approvals/" + a.id, { approve: false }); again(); }) }, "Reject")),
    a.kind === "correction_plan" && a.status === "done" && can("reconcile.view") && h("div", { class: "row gap" }, h("button", { onclick: act(async () => download(`${a.id}.csv`, await api(`/approvals/${a.id}/plan.csv`))) }, "Download plan")));
  return h("div", { class: "stack" }, head("Approvals", "Every change waits here until a second person decides. Nobody can approve their own request."),
    items.length ? items.map(card) : panel(null, h("p", {}, "Nothing is waiting. Send a correction, reminder, replay or access change from one of the prototypes and it will show up here.")));
}

export async function audit() {
  const r = await api("/audit");
  const tone = { denied: "bad", failed: "bad", pending: "warn", ok: "good", done: "good" };
  return h("div", { class: "stack" }, head("Audit trail", "Each entry carries a fingerprint of the one before it, so an edited or deleted entry breaks the chain."),
    notice(r.check.ok ? `The chain is intact across ${r.check.entries} entries.` : `The chain is broken at entry ${r.check.broken_at}.`, r.check.ok ? "" : "bad"),
    panel("Latest entries", table([{ label: "#", get: (e) => e.seq }, { label: "Time", get: (e) => when(e.at) }, { label: "Who", get: (e) => e.actor_name }, { label: "Action", get: (e) => e.action },
      { label: "Outcome", get: (e) => badge(e.outcome, tone[e.outcome]) }, { label: "Fingerprint", get: (e) => h("code", {}, e.hash.slice(0, 10)) }], r.entries)));
}

export async function view() {
  const r = await api("/toolkit");
  const names = { department: "Department", location: "Location", title: "Job title", hire_year: "Hire year", tenure_band: "Tenure band" };
  const chosen = new Set(["department", "location", "title", "hire_year"]);
  const out = h("div", { class: "gap" });
  const measure = async () => {
    if (!chosen.size) { out.replaceChildren(notice("Pick at least one field.", "warn")); return; }
    const x = await api("/toolkit/risk?fields=" + [...chosen].join(","));
    out.replaceChildren(h("dl", { class: "stats" }, [["Smallest group", x.k], ["People who stand alone", x.unique], [`In a group under ${x.threshold}`, `${x.below_threshold} of ${x.records}`]].map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v)))),
      h("p", { class: "gap" }, x.k >= x.threshold ? badge("Low risk", "good") : badge("Too identifying to share", "bad")));
  };
  await measure();
  return h("div", { class: "stack" }, head("Privacy toolkit", "The part a client keeps. It decides what enters, what is stored, who can read it and what may leave."),
    panel("What crosses the boundary", table([{ label: "Data", get: (b) => b.dataset.replaceAll("_", " ") }, { label: "Source", get: (b) => b.source }, { label: "Rows", num: true, get: (b) => b.rows.toLocaleString() },
      { label: "Altered", get: (b) => Object.entries(b.transformed).map(([k, v]) => `${k.replaceAll("_", " ")} (${v.replace("redact_text", "secrets removed").replace("mask", "last 4 only")})`).join(", ") || "none" },
      { label: "Dropped", get: (b) => Object.keys(b.dropped).map((k) => k.replaceAll("_", " ")).join(", ") || "none" }], r.boundary),
      h("p", { class: "foot" }, "The policy is a list of allowed fields. A field nobody listed is dropped. What's left is stored in an encrypted file.")),
    h("div", { class: "cols" },
      panel("What an outside service would see", h("p", { class: "small soft" }, "In the toolkit"), h("pre", { class: "wrap" }, r.outbound.before), h("p", { class: "small soft gap" }, "Sent outside"), h("pre", { class: "wrap" }, r.outbound.after)),
      panel("Could someone be picked out?", h("p", {}, "Even without names, a few ordinary facts can point to one person. Choose what a dataset would include."),
        h("div", { class: "row gap" }, r.risk_fields.map((f) => h("label", { class: "badge" }, h("input", { type: "checkbox", checked: chosen.has(f), onchange: act(async (e) => { e.target.checked ? chosen.add(f) : chosen.delete(f); await measure(); }) }), " " + names[f]))), out)),
    can("demo.reset") && state.session.auth === "demo" && panel("Start over", h("p", {}, "Empties the approval queue and reloads the sample data. Past requests and the audit trail are kept."), h("button", { class: "gap", onclick: act(async () => { await api("/reset", {}); toast("The demo is back to its starting state."); again(); }) }, "Reset the demo")));
}
