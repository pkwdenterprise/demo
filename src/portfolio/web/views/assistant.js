import { act, api, h, head, me, panel, requested } from "../lib.js";

const EXAMPLES = ["How do I request leave?", "I moved to a new home", "Where is my paystub?", "Give Sam Okafor a raise"];

export async function view() {
  const chat = h("div", { class: "chat", "aria-live": "polite" });
  let task = null, values = {};
  const input = h("input", { type: "text", "aria-label": "Your message", placeholder: "What do you need to do?", maxlength: "500" });
  const say = (text) => chat.append(h("div", { class: "me" }, text));
  const bot = (...kids) => { chat.append(h("div", { class: "bot" }, kids)); chat.lastChild.scrollIntoView({ block: "nearest" }); };

  const send = async (text, choice) => {
    say(text);
    // While details are being collected, an answer belongs to the current task.
    let r = await api("/assistant", { text: choice ? "" : text, task_id: choice || task, values });
    if (task && !choice && r.status === "need" && Object.keys(r.values).length === Object.keys(values).length) {
      const other = await api("/assistant", { text });
      if (other.task && other.task.id !== task) r = other;
    }
    task = r.status === "need" ? r.task.id : null;
    values = r.status === "need" ? r.values : {};
    if (r.status === "choose") return bot(h("p", {}, r.message), h("div", { class: "row" }, r.options.map((o) => h("button", { onclick: act(() => send(o.name, o.id)) }, o.name))));
    if (r.status === "unknown") return bot(h("p", {}, r.message));
    const policy = h("div", { class: "policy" }, h("strong", {}, r.policy.title), ` (${r.policy.id})`, h("div", {}, r.policy.text));
    if (r.status === "blocked") return bot(h("p", {}, r.message.split(".")[0] + "."), policy);

    const path = h("div", {}, h("div", { class: "crumbs" }, r.task.path.map((p) => h("span", {}, p))), h("div", { class: "small soft" }, `Simulated link: ${r.link}`));
    if (r.status === "need") {
      const known = Object.values(r.values);
      return bot(known.length ? null : path, known.length ? null : policy, r.problem && h("p", { class: "notice warn" }, r.problem), h("p", {}, h("strong", {}, r.ask.label + "?"), r.ask.type === "date" ? " A date like December 28 works." : r.ask.type === "worker" ? " Use a full name or worker ID." : ""),
        r.ask.options && h("div", { class: "row" }, r.ask.options.map((o) => h("button", { onclick: act(() => send(o)) }, o))));
    }
    const slot = h("div", {}), final = { task_id: r.task.id, values: r.values };
    bot(path, policy, r.writes ? h("p", {}, h("strong", {}, r.draft + "."), " Nothing is sent until you confirm.") : h("p", {}, r.task.next),
      r.writes && h("div", { class: "row" }, h("button", { class: "primary", onclick: act(async () => { const item = await api("/assistant/confirm", final); slot.replaceChildren(h("p", { class: "notice" }, `Submitted as ${item.id}. ${r.task.next}`)); document.dispatchEvent(new Event("refreshnav")); }) }, "Confirm and submit")), slot);
  };

  const form = h("form", { class: "askbar", onsubmit: act(async () => { const t = input.value.trim(); if (!t) return; input.value = ""; await send(t); input.focus(); }) }, input, h("button", { class: "primary" }, "Send"));
  await send(EXAMPLES[0]);
  return h("div", { class: "stack" }, head("Navigation Assistant", `${me().name} can ask in everyday words. Answers come only from the approved task list for their role, and nothing is submitted without a confirmation.`),
    panel(null, chat, h("div", { class: "gap" }, form), h("div", { class: "row gap" }, h("span", { class: "small soft" }, "Try:"), EXAMPLES.map((x) => h("button", { class: "try", onclick: act(() => { task = null; values = {}; return send(x); }) }, x)))));
}
