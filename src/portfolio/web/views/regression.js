import { answer, api, badge, h, head, panel, table } from "../lib.js";

export async function view() {
  const r = await api("/regression");
  const failed = r.tests.filter((t) => t.outcome === "regression");
  const mark = (v) => badge(v === "pass" ? "Pass" : "Fail", v === "pass" ? "good" : "bad");
  const columns = [{ label: "Test", get: (t) => t.name }, { label: "Area", get: (t) => t.area }, { label: "Baseline", get: (t) => mark(t.baseline) }, { label: "Candidate", get: (t) => mark(t.candidate) }];
  const c = r.coverage;
  return h("div", { class: "stack" },
    head("Regression Testing", `Baseline: ${r.versions.contract[0]} and ${r.versions.workflow[0]}. Candidate: ${r.versions.contract[1]} and ${r.versions.workflow[1]}. The same tests run against both.`),
    panel(null, h("dl", { class: "stats" }, [["Tests run", r.tests.length], ["Regressions", failed.length], ["Breaking changes", r.changes.filter((x) => x.breaking).length], ["Safe additions", r.changes.filter((x) => !x.breaking).length], ["Contract rules covered", `${c.covered} of ${c.total}`]]
      .map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v))))),
    h("div", { class: "cols" }, answer(r.answer, "Impact"), h("div", { class: "stack" },
      panel("What changed", table([{ label: "Change", get: (x) => x.path.split("/").pop() }, { label: "Kind", get: (x) => x.kind }, { label: "Before", get: (x) => x.before }, { label: "After", get: (x) => x.after },
        { label: "", get: (x) => badge(x.breaking ? "Breaking" : "Safe", x.breaking ? "bad" : "good") }], r.changes)),
      panel("Regressions", table(columns, failed)),
      panel(null, h("details", {}, h("summary", {}, `All ${r.tests.length} tests`), table(columns, r.tests)), h("details", { class: "gap" }, h("summary", {}, `${c.missing.length} contract rules without a test`), h("p", { class: "small" }, c.missing.join(", ")))))));
}
