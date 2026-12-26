import { act, answer, api, badge, can, h, head, money, panel, requested } from "../lib.js";

export async function view() {
  const data = await api("/reconcile");
  const chosen = new Set();
  const detail = h("div", { class: "stack" });
  const outcome = h("div", {});
  const send = h("button", { class: "primary", disabled: true, onclick: act(async () => {
    outcome.replaceChildren(requested(await api("/reconcile/plan", { findings: [...chosen] })));
    document.dispatchEvent(new Event("refreshnav"));
  }) }, "Select corrections");
  const label = () => { send.textContent = chosen.size ? `Send ${chosen.size} for approval` : "Select corrections"; send.disabled = !chosen.size; };

  const open = async (f, button) => {
    list.querySelectorAll("button.item").forEach((b) => b.setAttribute("aria-pressed", b === button));
    const { finding, answer: a } = await api("/reconcile/" + f.id);
    const v = finding.vendor, w = finding.hr;
    const rows = [["Worker ID", w?.worker_id, v?.raw_id], ["Name", w?.name, v?.name], ["Annual salary", w && money(w.annual_salary), v && money(v.salary)],
      [f.system === "benefits" ? "Hire date / coverage start" : "Hire date", w?.hire_date, v?.hire_date], ["Status", w?.status, v && (v.active ? "Active" : "Ended")]];
    if (f.system === "payroll") rows.push(["Pay group", w?.pay_group, v?.code]);
    detail.replaceChildren(answer(a, finding.name), panel("Side by side", h("div", { class: "scroll" }, h("table", {},
      h("thead", {}, h("tr", {}, ["", "Workday HR", f.system_label].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, rows.map(([k, a1, b1]) => h("tr", {}, h("th", { scope: "row" }, k), h("td", {}, a1 ?? "none"), h("td", {}, b1 ?? "none"))))))));
  };

  const list = h("ul", { class: "list" }, data.findings.map((f) => {
    const fixable = !f.fix.action.startsWith("Investigate");
    const button = h("button", { class: "item", "aria-pressed": "false", onclick: (e) => open(f, e.currentTarget) },
      h("strong", {}, f.name), h("span", { class: "num" }, f.delta ? money(f.delta, true) : ""), h("span", { class: "small soft" }, `${f.label} · ${f.system_label}`));
    return h("li", { class: "pick" }, h("label", {}, h("input", { type: "checkbox", disabled: !fixable || !can("propose.correction_plan"), "aria-label": `Include ${f.name}: ${f.label}`,
      onchange: (e) => { e.target.checked ? chosen.add(f.id) : chosen.delete(f.id); label(); } })), button);
  }));

  const line = (t, k, sign) => h("td", { class: "num" }, money(t[k], sign));
  const view = h("div", { class: "stack" },
    head("Reconciliation", "Every worker in HR is matched by ID to the payroll and benefits files. Names are never used to match, so two people called Jordan Lee stay separate."),
    panel("Annual pay, tied out", h("div", { class: "scroll" }, h("table", {},
      h("thead", {}, h("tr", {}, ["System", "HR total", "Vendor total", "Difference", "Explained below", "Left over"].map((t, i) => h("th", { class: i && "num", scope: "col" }, t)))),
      h("tbody", {}, data.totals.map((t) => h("tr", {}, h("td", {}, t.label), line(t, "hr_total"), line(t, "vendor_total"), line(t, "difference", true), line(t, "explained", true),
        h("td", { class: "num" }, badge(money(t.unexplained), t.unexplained ? "bad" : "good")))))))),
    outcome,
    h("div", { class: "cols" }, h("section", { class: "panel" }, h("div", { class: "row between" }, h("h2", {}, `${data.findings.length} discrepancies`), can("propose.correction_plan") && send), h("div", { class: "gap" }, list)), detail));
  const first = data.findings.findIndex((f) => f.id === "payroll-salary_mismatch-21016");
  await open(data.findings[first], list.querySelectorAll("button.item")[first]);
  return view;
}
