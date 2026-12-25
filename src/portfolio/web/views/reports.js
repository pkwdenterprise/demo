import { act, api, askBar, download, h, head, money, notice, panel, table } from "../lib.js";

const START = "Turnover by department in 2026";

export async function view() {
  const out = h("div", { class: "stack" });
  const ask = async (question) => {
    const r = await api("/reports/ask", { question });
    if (r.status !== "ok") { out.replaceChildren(notice(r.message, r.status === "blocked" ? "bad" : "warn")); return; }
    const dims = r.plan.dimensions, pay = r.plan.measure === "average_salary";
    const show = (x) => x.hidden ? "hidden" : x.value == null ? "none" : pay ? money(x.value) : r.plan.measure === "turnover" ? x.value + "%" : x.value.toLocaleString();
    const top = Math.max(...r.rows.map((x) => x.value || 0), 1);
    const people = h("div", {});
    const drill = act(async (e) => {
      const x = r.rows[e.currentTarget.dataset.row];
      const d = await api("/reports/drill", { plan: r.plan, group: Object.fromEntries(dims.map((k) => [k, x[k]])) });
      people.replaceChildren(d.status !== "ok" ? notice(d.message, "warn") : panel(`${d.rows.length} workers${dims.length ? ": " + dims.map((k) => x[k]).join(", ") : ""}`, table([
        { label: "ID", get: (w) => w.worker_id }, { label: "Name", get: (w) => w.name }, { label: "Title", get: (w) => w.title }, { label: "Location", get: (w) => w.location },
        { label: "Hired", get: (w) => w.hire_date }, { label: "Left", get: (w) => w.termination_date || "" }], d.rows)));
      people.scrollIntoView({ block: "nearest" });
    });
    const bars = h("div", { class: "bars" }, r.rows.map((x) => {
      const bar = h("div", { class: "bar" });
      bar.style.width = `${((x.value || 0) / top) * 100}%`;
      return [h("span", {}, dims.map((d) => x[d]).join(", ") || "Total"), bar, h("span", { class: "v" }, show(x))];
    }));
    const when = r.plan.as_of ? `as of ${r.plan.as_of}` : `${r.plan.start} to ${r.plan.end}`;
    out.replaceChildren(h("div", { class: "cols" },
      panel(`${r.label}, ${when}`, r.rows.length ? bars : h("p", { class: "soft" }, "No workers match."), h("ul", { class: "foot" }, r.notes.map((n) => h("li", {}, n)))),
      h("div", { class: "stack" },
        h("section", { class: "panel" }, h("div", { class: "row between" }, h("h2", {}, "Table"), h("button", { onclick: act(async () => download(`${r.plan.measure}-${r.plan_id}.csv`, await api("/reports/csv", r.plan))) }, "Download CSV")),
          table([...dims.map((d) => ({ label: d[0].toUpperCase() + d.slice(1), get: (x) => x[d] })), { label: r.label, num: true, get: show },
            { label: r.plan.measure === "turnover" ? "Left" : "People", num: true, get: (x) => x.people },
            { label: "", num: true, get: (x) => x.people > 0 && !x.hidden ? h("button", { class: "link", "data-row": String(r.rows.indexOf(x)), onclick: drill }, "Show people") : "" }], r.rows)),
        panel("Query plan", h("div", { class: "evidence" }, h("dl", {},
          Object.entries({ Measure: r.label, "Grouped by": dims.join(", ") || "nothing", Filters: Object.entries(r.plan.filters).map(([k, v]) => `${k} is ${v.join(" or ")}`).join("; ") || "none", Dates: when, "Plan ID": r.plan_id, "Read by": r.engine === "rules" ? "rules parser" : r.engine })
            .map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]))),
          h("details", { class: "gap" }, h("summary", {}, "SQL and sources"), h("pre", {}, r.sql), h("ul", { class: "small gap" }, r.lineage.map((l) => h("li", {}, `${l.field}: ${l.from}`))))))), people);
  };
  await ask(START);
  const examples = [START, "Headcount by department as of 2026-06-30", "Terminations by tenure and location in 2026", "Average salary by department as of today", "Headcount by department"];
  return h("div", { class: "stack" }, head("Report Builder", "Ask for a report in your own words. The question becomes a plan made only of approved fields. If a date is unclear or a field is off limits, it says so."),
    panel(null, askBar("Describe the report you need", examples, ask, START)), out);
}
