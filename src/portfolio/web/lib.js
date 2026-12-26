// Small DOM helpers. Text always goes in as text nodes, so data can never become markup.
export function h(tag, props, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "class") node.className = v;
    else if (k in node && typeof v !== "string") node[k] = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...kids.flat(Infinity).filter((k) => k != null && k !== false).map((k) => (k instanceof Node ? k : String(k))));
  return node;
}

export const state = { session: null, user: null };
export const me = () => state.session.personas.find((p) => p.id === state.user);
export const can = (action) => me().actions.includes(action);

export async function api(path, body, method) {
  const reply = await fetch("/api" + path, {
    method: method || (body === undefined ? "GET" : "POST"),
    headers: { "X-Demo-User": state.user, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const isJson = (reply.headers.get("content-type") || "").includes("json");
  const data = isJson ? await reply.json() : await reply.text();
  if (reply.status === 401 && state.session?.auth === "oidc") { location.assign("/?signin=ended"); return new Promise(() => {}); }
  if (!reply.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Try again.");
  return data;
}

export const money = (c, signed) => {
  const s = (Math.abs(c) / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });
  return (c < 0 ? "−" : signed && c > 0 ? "+" : "") + s;
};

let timer;
export function toast(text) {
  const t = document.getElementById("toast");
  t.textContent = text;
  t.classList.add("on");
  clearTimeout(timer);
  timer = setTimeout(() => t.classList.remove("on"), 4000);
}

/** Runs an action with the button disabled, and shows any error in a toast. */
export const act = (fn) => async (event) => {
  const b = event.submitter || event.currentTarget;
  event.preventDefault();
  if (b && "disabled" in b) b.disabled = true;
  try { await fn(event); } catch (e) { toast(e.message); } finally { if (b && "disabled" in b) b.disabled = false; }
};

export const head = (title, text) => h("div", { class: "head" }, h("h1", {}, title), h("p", {}, text));
export const panel = (title, ...kids) => h("section", { class: "panel" }, title && h("h2", {}, title), ...kids);
export const badge = (text, tone = "") => h("span", { class: "badge " + tone }, text);
export const notice = (text, tone = "") => h("p", { class: "notice " + tone }, text);

export function table(columns, rows, opts = {}) {
  return h("div", { class: "scroll" }, h("table", {},
    h("thead", {}, h("tr", {}, columns.map((c) => h("th", { class: c.num && "num", scope: "col" }, c.label)))),
    h("tbody", {}, rows.map((r) => h("tr", { class: opts.rowClass?.(r) }, columns.map((c) => h("td", { class: c.num && "num" }, c.get(r))))))));
}

export function askBar(label, examples, onAsk, value = "") {
  const input = h("input", { type: "text", "aria-label": label, placeholder: label, maxlength: "500", value });
  const form = h("form", { class: "askbar", onsubmit: act(() => input.value.trim() && onAsk(input.value.trim())) }, input, h("button", { class: "primary" }, "Ask"));
  return h("div", { class: "stack" }, form, h("div", { class: "row" }, h("span", { class: "small soft" }, "Try:"),
    examples.map((x) => h("button", { class: "try", type: "button", onclick: act(() => { input.value = x; return onAsk(x); }) }, x))));
}

export function download(name, text) {
  const a = h("a", { href: URL.createObjectURL(new Blob([text], { type: "text/csv" })), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

const KIND = { fact: "Fact", inference: "Likely", unresolved: "Not resolved", recommendation: "Next step" };
const words = (k) => k.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const show = (v) => v == null ? "none" : v === true ? "yes" : v === false ? "no" : Array.isArray(v) ? (v.length ? v.map(show).join(", ") : "none")
  : typeof v === "object" ? Object.entries(v).map(([k, x]) => `${words(k)}: ${show(x)}`).join("; ") : String(v);

function evidence(item) {
  return h("div", { class: "evidence" }, h("strong", {}, item.summary), h("div", { class: "soft" }, item.source),
    h("dl", {}, Object.entries(item.data).filter(([, v]) => v != null).map(([k, v]) => [h("dt", {}, words(k)), h("dd", {}, show(v))])));
}

/** The shared answer view: labelled sentences, each with the records that support it. */
export function answer(a, title = "What happened") {
  const byId = Object.fromEntries(a.evidence.map((e) => [e.id, e]));
  const line = (s) => {
    const slot = h("div", {});
    const chips = s.cites.map((id) => h("button", {
      class: "cite", type: "button", "aria-expanded": "false", title: "Show this record",
      onclick: (e) => {
        const open = e.currentTarget.getAttribute("aria-expanded") === "true";
        chips.forEach((c) => c.setAttribute("aria-expanded", "false"));
        slot.replaceChildren();
        if (!open) { e.currentTarget.setAttribute("aria-expanded", "true"); slot.append(evidence(byId[id])); }
      },
    }, id));
    return h("li", {}, h("span", { class: "kind " + s.kind }, KIND[s.kind]), h("div", {}, h("div", { class: "text" }, s.text), h("div", { class: "cites" }, chips), slot));
  };
  return panel(title, h("ul", { class: "answer" }, a.statements.map(line)),
    a.note && h("div", { class: "gap" }, notice(a.note, "warn")),
    h("p", { class: "foot" }, a.engine === "rules" ? "Every figure comes from the records shown above." : `Worded by ${a.engine}. Every figure was checked against the records.`,
      a.rejected.length > 0 && ` ${a.rejected.length} ${a.rejected.length === 1 ? "sentence" : "sentences"} failed the check and ${a.rejected.length === 1 ? "was" : "were"} removed.`));
}

/** The outcome of sending something for approval. */
export function requested(item) {
  const text = { pending: `Sent for approval as ${item.id}. A second person has to approve it.`, done: `${item.id} was approved. ${item.result?.message || ""}` }[item.status] || `${item.id} is ${item.status}.`;
  return h("p", { class: "notice" }, text + " ", h("a", { href: "#/approvals" }, "Open approvals"));
}
