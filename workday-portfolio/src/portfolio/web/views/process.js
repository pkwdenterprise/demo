import { act, answer, api, badge, can, h, head, panel, requested, table } from "../lib.js";

const V = { stalled: ["Stalled", "bad"], not_routed: ["No owner", "bad"], on_track: ["On track", "good"], record_gap: ["Missing record", "warn"], complete: ["Complete", "good"] };
const S = { done: "Done", open: "In progress", waiting: "Waiting", not_routed: "Nobody assigned", missing_event: "No completion event" };

function levels(steps) {
  const by = Object.fromEntries(steps.map((s) => [s.id, s])), depth = (s) => s.depends_on.length ? 1 + Math.max(...s.depends_on.map((d) => depth(by[d]))) : 0;
  const out = [];
  steps.forEach((s) => (out[depth(s)] ||= []).push(s));
  return out;
}

export async function view() {
  const items = await api("/process");
  const detail = h("div", { class: "stack" });
  const open = async (id, button) => {
    list.querySelectorAll("button.item").forEach((b) => b.setAttribute("aria-pressed", b === button));
    const r = await api("/process/" + id);
    const names = Object.fromEntries(r.steps.map((s) => [s.id, s.name]));
    const outcome = h("div", {});
    detail.replaceChildren(
      panel(`${r.instance.process} workflow, version ${r.instance.version}`, h("div", { class: "graph" }, levels(r.steps).map((l) => h("div", { class: "level" }, l.map((s) => {
        const late = s.status === "open" && s.overdue > 0;
        return h("div", { class: `step ${late ? "late" : s.status}` }, h("b", {}, s.name), h("div", {}, late ? `${s.overdue} hours late` : S[s.status]), h("div", { class: "soft" }, s.actor || s.owner_role));
      }))))),
      answer(r.answer, r.instance.subject),
      ...(!r.proposal || !can("propose.escalation") ? [] : [panel("Move it along", h("p", {}, r.proposal.message, " This sends a reminder only. It can't approve or skip a step."), h("div", { class: "gap row" },
        h("button", { class: "primary", onclick: act(async () => { outcome.replaceChildren(requested(await api(`/process/${id}/escalate`, {}))); document.dispatchEvent(new Event("refreshnav")); }) }, "Request reminder")), h("div", { class: "gap" }, outcome))]),
      panel(null, h("details", {}, h("summary", {}, `Event log, ${r.events.length} entries`), table([{ label: "Time", get: (e) => e.at.replace("T", " ") }, { label: "Step", get: (e) => names[e.step] }, { label: "Event", get: (e) => e.action.replace("_", " ") }, { label: "By", get: (e) => e.actor }], r.events))));
  };
  const list = h("ul", { class: "list" }, items.map((i) => h("li", {}, h("button", { class: "item", "aria-pressed": "false", onclick: (e) => open(i.instance_id, e.currentTarget) },
    h("strong", {}, i.subject), badge(...V[i.verdict]), h("span", { class: "small soft" }, `${i.instance_id} · ${i.process}`)))));
  await open(items[0].instance_id, list.querySelector("button"));
  return h("div", { class: "stack" }, head("Process Detective", "Open transactions, checked against their workflow. It separates the step that's holding things up from steps that are simply running in parallel."),
    h("div", { class: "cols wide" }, panel("Transactions", list), detail));
}
