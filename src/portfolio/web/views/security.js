import { act, answer, api, askBar, badge, can, h, head, notice, panel, requested, table } from "../lib.js";

const START = "Why can't Dana Whitfield view compensation for Taylor Brandt?";
const R = { pass: ["Pass", "good"], fail: ["Stops here", "bad"], "out of scope": ["Out of scope", "warn"] };

export async function view() {
  const lists = await api("/security/people");
  const out = h("div", { class: "stack" });
  const pick = (label, options) => { const s = h("select", {}, options); return [h("label", {}, label, s), s]; };
  const person = (p) => h("option", { value: p.worker_id }, `${p.name}, ${p.department}`);
  const [uL, u] = pick("Person", lists.users.map(person)), [aL, a] = pick("Wants to", [h("option", { value: "view" }, "View"), h("option", { value: "modify" }, "Modify")]);
  const [dL, d] = pick("Data", lists.domains.map((x) => h("option", { value: x }, x))), [tL, t] = pick("Belonging to", lists.targets.map(person));

  const show = (r) => {
    if (r.status !== "ok") { out.replaceChildren(notice(r.message, "warn")); return; }
    const q = r.request;
    u.value = q.user; a.value = q.action; d.value = q.domain; t.value = q.target;
    const outcome = h("div", { class: "gap" });
    const body = { user: q.user, action: q.action, domain: q.domain, target: q.target };
    const propose = (o) => act(async () => { outcome.replaceChildren(requested(await api("/security/propose", { ...body, option: o.id }))); document.dispatchEvent(new Event("refreshnav")); });
    out.replaceChildren(h("div", { class: "cols" },
      panel("How the decision was made", h("p", {}, badge(r.decision.allowed ? "Allowed" : "Refused", r.decision.allowed ? "good" : "bad"), ` ${q.user_name} → ${q.action} ${q.domain.toLowerCase()} → ${q.target_name}`),
        h("ol", { class: "trace gap" }, r.decision.trace.map((x) => h("li", {}, badge(...R[x.result]), h("span", {}, x.check, x.policy && h("span", { class: "soft small" }, ` (${x.policy})`))))),
        h("p", { class: "foot" }, "A block always wins. Without a matching rule, the answer is no.")),
      h("div", { class: "stack" }, answer(r.answer, "Why"),
        ...(r.options.length ? [panel("Changes that would work, smallest first", table([
          { label: "Change", get: (o) => o.label }, { label: "Records opened", num: true, get: (o) => o.new_records }, { label: "Also opens", get: (o) => o.also_opens.join(", ") || "nothing else" },
          { label: "", get: (o) => o.broad ? badge("Too broad", "bad") : can("propose.security_change") ? h("button", { onclick: propose(o) }, "Request") : "" }], r.options),
          h("p", { class: "foot" }, "Each change was tried on a copy of the rules. Records opened counts every person and record it would newly expose."), outcome)] : []))));
  };
  const ask = async (question) => show(await api("/security/ask", { question }));
  await ask(START);
  return h("div", { class: "stack" }, head("Security Detective", "Ask why someone can't see or change something. It follows the rules in order, then measures what each possible fix would expose."),
    panel(null, askBar("Ask about someone's access", [START, "Why can't Jules Adeyemi view compensation for Remy Halloran?", "Can Avery Chen view payroll results for Jordan Ellis?"], ask, START),
      h("details", { class: "gap" }, h("summary", {}, "Choose from lists instead"), h("div", { class: "fields" }, uL, aL, dL, tL),
        h("button", { class: "gap", onclick: act(async () => show(await api("/security/check", { user: u.value, action: a.value, domain: d.value, target: t.value }))) }, "Check access"))), out);
}
