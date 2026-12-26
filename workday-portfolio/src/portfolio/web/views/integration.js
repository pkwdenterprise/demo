import { act, answer, api, badge, can, h, head, notice, panel, requested, table } from "../lib.js";

export async function view() {
  const runs = await api("/integration");
  const detail = h("div", { class: "stack" });
  const open = async (id, button) => {
    list.querySelectorAll("button.item").forEach((b) => b.setAttribute("aria-pressed", b === button));
    const r = await api("/integration/" + id);
    const outcome = h("div", { class: "gap" });
    const replay = h("button", { disabled: true, onclick: act(async () => { outcome.replaceChildren(requested(await api(`/integration/${id}/replay`, {}))); document.dispatchEvent(new Event("refreshnav")); }) }, "Request replay");
    const test = h("button", { class: "primary", onclick: act(async () => {
      const d = await api(`/integration/${id}/dry-run`, {});
      replay.disabled = !d.accepted;
      outcome.replaceChildren(notice(d.accepted ? `The vendor would accept this file: ${d.would_import} records. Nothing was imported.` : `The vendor would reject this file: ${(d.errors || [d.error]).join("; ")}`, d.accepted ? "" : "bad"));
    }) }, "Run a dry run");
    const fix = r.can_replay && can("propose.integration_replay") && panel(r.diff.length ? "Test the fix" : "Send it again",
      r.diff.length ? h("pre", {}, r.diff.filter((l) => !l.startsWith("@@")).map((l) => h("span", { class: "ln " + (l[0] === "-" ? "del" : l[0] === "+" ? "add" : "") }, l))) : h("p", {}, "The file doesn't need to change."),
      h("p", { class: "gap small soft" }, `Replay key ${r.idempotency_key}. The vendor ignores a second file with the same key.`), h("div", { class: "row gap" }, test, replay), outcome);
    detail.replaceChildren(answer(r.answer, `${r.run.run_id}: ${r.label}`), ...(fix ? [fix] : []),
      panel("Payload sent", h("pre", {}, r.payload.split("\n").map((l, i) => h("span", { class: "ln" + (r.highlights.includes(i + 1) ? " hit" : "") }, `${String(i + 1).padStart(3)}  ${l}`)))),
      panel(`Log for ${r.run.correlation_id}`, table([{ label: "Time", get: (l) => l.at.replace("T", " ") }, { label: "Message", get: (l) => l.message }], r.logs), h("p", { class: "foot" }, "Passwords, tokens and keys are removed before the log is stored.")));
  };
  const list = h("ul", { class: "list" }, runs.map((r) => h("li", {}, h("button", { class: "item", "aria-pressed": "false", onclick: (e) => open(r.run_id, e.currentTarget) },
    h("strong", {}, r.name), badge(r.label, r.kind === "unknown" ? "warn" : ""), h("span", { class: "small soft" }, `${r.run_id} · ${r.started_at.replace("T", " ")} · HTTP ${r.http_status}`)))));
  await open(runs[0].run_id, list.querySelector("button"));
  return h("div", { class: "stack" }, head("Integration Detective", "Failed runs, with the file, the log and the vendor's reply read together. A fix is offered only when the records prove it."),
    h("div", { class: "cols wide" }, panel("Failed runs", list), detail));
}
