import { answer, api, askBar, badge, h, head, money, notice, panel, table } from "../lib.js";

const START = "Why did Jordan Ellis's net pay drop by $800?";

export async function view() {
  const out = h("div", { class: "stack" });
  const ask = async (question) => {
    const r = await api("/payroll/ask", { question });
    if (r.status !== "ok") {
      out.replaceChildren(panel(null, h("p", {}, r.message), r.options?.length > 0 && h("div", { class: "row gap" },
        r.options.map((o) => h("button", { onclick: () => ask(o.worker_id) }, `${o.name}, ${o.title}, ${o.location}`)))));
      return;
    }
    const c = r.comparison;
    const rows = [...c.components];
    if (c.unresolved) rows.push({ component: "Not on any pay line", before: null, after: null, delta: c.unresolved, gap: true });
    rows.push({ component: "Net pay", before: c.net_before, after: c.net_after, delta: c.net_change, total: true });
    out.replaceChildren(h("div", { class: "cols" },
      answer(r.answer, `${r.name}, period ${c.before.period} to ${c.after.period}`),
      panel("The arithmetic", table([
        { label: "Pay line", get: (x) => x.component },
        { label: "Before", num: true, get: (x) => x.before == null ? "" : money(x.before) },
        { label: "After", num: true, get: (x) => x.after == null ? "" : money(x.after) },
        { label: "Change", num: true, get: (x) => x.delta ? money(x.delta, true) : "none" },
        { label: "Cause", get: (x) => x.cause ? badge(x.cause, "good") : x.gap || (x.delta && !x.follows_pay && !x.total) ? badge("Not found", "warn") : x.follows_pay ? badge("Not verified") : "" },
      ], rows, { rowClass: (x) => x.total && "total" }), h("p", { class: "foot" }, "The changes always add up to the net change. Amounts come from payroll; nothing here is recalculated."))));
  };
  await ask(START);
  return h("div", { class: "stack" }, head("Payroll Detective", "Ask about someone's pay. The two latest periods are compared line by line, and anything the records can't explain is said plainly."),
    panel(null, askBar("Ask about an employee's pay", [START, "What changed for Taylor Brandt?", "Explain Remy Halloran's paycheck", "Why did Jordan Lee's pay change?"], ask, START)), out);
}
