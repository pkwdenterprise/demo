import { act, api, can, h, head, me, notice, panel, state, toast } from "./lib.js";
import * as assistant from "./views/assistant.js";
import * as integration from "./views/integration.js";
import * as payroll from "./views/payroll.js";
import * as process from "./views/process.js";
import * as reconcile from "./views/reconcile.js";
import * as regression from "./views/regression.js";
import * as reports from "./views/reports.js";
import * as security from "./views/security.js";
import * as toolkit from "./views/toolkit.js";

// `as` is the persona whose job this is.
const APPS = [
  { id: "reconcile", name: "Reconciliation", needs: "reconcile.view", as: "21002", view: reconcile.view, q: "Which records disagree between HR, payroll and benefits?", d: "Compares three systems, ties the totals out to the cent and drafts corrections." },
  { id: "payroll", name: "Payroll Detective", needs: "payroll.view", as: "21002", view: payroll.view, q: "Why did this paycheck drop by $800?", d: "Breaks the change into pay lines and links each one to an HR event." },
  { id: "reports", name: "Report Builder", needs: "reports.view", as: "21003", view: reports.view, q: "What was turnover by department this year?", d: "Turns a question into a checked query plan. Shows the plan, SQL and sources." },
  { id: "process", name: "Process Detective", needs: "process.view", as: "21004", view: process.view, q: "Why is this onboarding stuck?", d: "Replays the event log, finds the blocking step and names who has it." },
  { id: "integration", name: "Integration Detective", needs: "integration.view", as: "21004", view: integration.view, q: "Why did last night's export fail?", d: "Classifies the failure, proposes a fix, tests it and replays without duplicates." },
  { id: "regression", name: "Regression Testing", needs: "regression.view", as: "21004", view: regression.view, q: "What will this release break?", d: "Compares two contract and workflow versions and runs tests against both." },
  { id: "security", name: "Security Detective", needs: "security.view", as: "21004", view: security.view, q: "Why can't this manager see that record?", d: "Traces the access decision and measures the smallest change that would fix it." },
  { id: "assistant", name: "Navigation Assistant", needs: "assistant.use", as: "21006", view: assistant.view, q: "Where do I request leave?", d: "Finds the approved task, asks for what's missing and confirms before submitting." },
];
const TOOLS = [
  { id: "approvals", name: "Approvals", needs: "approvals.view", as: "21001", view: toolkit.approvals },
  { id: "audit", name: "Audit trail", needs: "audit.view", as: "21004", view: toolkit.audit },
  { id: "toolkit", name: "Privacy toolkit", needs: "toolkit.view", as: "21004", view: toolkit.view },
];
const ALL = [...APPS, ...TOOLS];
const main = document.getElementById("main");
let current = 0;

function setUser(id) {
  state.user = id;
  try { sessionStorage.setItem("persona", id); } catch { /* storage is optional */ }
}

function top() {
  if (state.session.auth === "oidc") return document.getElementById("top").replaceChildren(
    h("a", { class: "brand", href: "#/" }, h("img", { src: "icon.svg", alt: "" }), "Workday Demo Portfolio"),
    me() ? h("div", { class: "who" }, h("span", {}, me().name), h("button", { type: "button", onclick: act(async () => { await fetch("/auth/logout", { method: "POST" }); location.assign("/?signin=out"); }) }, "Sign out")) : "");
  const select = h("select", { id: "persona", onchange: (e) => { setUser(e.target.value); render(false); } },
    state.session.personas.map((p) => h("option", { value: p.id, selected: p.id === state.user }, `${p.name}, ${p.title}`)));
  document.getElementById("top").replaceChildren(
    h("a", { class: "brand", href: "#/" }, h("img", { src: "icon.svg", alt: "" }), "Workday Demo Portfolio"),
    h("span", { class: "tag" }, "Synthetic data. Not affiliated with Workday."),
    h("div", { class: "who" }, h("label", { for: "persona" }, "Viewing as"), select));
}

async function nav(active) {
  const link = (a) => h("a", { href: "#/" + a.id, "aria-current": a.id === active && "page", "data-locked": !can(a.needs) }, a.name);
  const items = Object.fromEntries(ALL.map((a) => [a.id, link(a)]));
  document.getElementById("nav").replaceChildren(h("h2", {}, "Prototypes"), ...APPS.map((a) => items[a.id]), h("h2", {}, "Shared toolkit"), ...TOOLS.map((a) => items[a.id]));
  const bar = document.getElementById("nav"), here = items[active];
  if (here && bar.scrollWidth > bar.clientWidth) bar.scrollLeft = here.offsetLeft - 16;
  if (can("approvals.view")) {
    const waiting = (await api("/approvals").catch(() => [])).filter((a) => a.can_decide).length;
    if (waiting) items.approvals.append(h("span", { class: "count", "aria-label": `${waiting} waiting` }, waiting));
  }
}
export const refreshNav = () => nav(location.hash.slice(2));

function home() {
  return h("div", { class: "stack" },
    head("Eight questions HR and payroll teams ask every week", "Each one is a working prototype. Every answer is traced to the records behind it, and a person approves every change."),
    h("div", { class: "cards" }, APPS.map((a) => h("a", { class: "card", href: "#/" + a.id }, h("span", { class: "q" }, a.q), h("span", { class: "n" }, a.name), h("span", { class: "soft" }, a.d)))),
    panel("What they share",
      h("p", {}, "All eight run on one toolkit: data is filtered as it arrives, stored encrypted, checked against permissions before it's read, and never changed without a second person's approval. ", h("a", { href: "#/toolkit" }, "See the privacy toolkit")),
      h("p", { class: "gap soft" }, "Larkfield Group and its 134 workers are invented. The tenant is simulated, and nothing here has been tested against a live Workday system.")));
}

function blocked(app) {
  const other = state.session.auth !== "oidc" && state.session.personas.find((p) => p.id === app.as);
  return h("div", { class: "stack" }, head(app.name, `${me().name} doesn't have permission to open this.`),
    panel(null, h("p", {}, "Permission is checked on the server before any data is read, and the refusal is recorded in the audit trail."),
      other && h("div", { class: "gap" }, h("button", { class: "primary", onclick: () => { setUser(other.id); render(false); } }, `Continue as ${other.name}`))));
}

function signIn() {
  const why = { failed: "That sign-in didn't work. Try again.", unknown: "You're signed in at your company, but you don't have access to this app. Ask its owner to add you.", ended: "Your session ended. Sign in again.", out: "You're signed out." }[new URLSearchParams(location.search).get("signin")];
  top();
  document.getElementById("nav").replaceChildren();
  main.replaceChildren(h("div", { class: "stack" }, head("Sign in", "Use your company account."), why && notice(why),
    h("div", {}, h("a", { class: "button primary", href: "/auth/login" }, "Sign in"))));
}

async function render(navigated = true) {
  const run = ++current;
  const app = ALL.find((a) => a.id === location.hash.slice(2));
  if (app && navigated && !can(app.needs) && state.session.auth !== "oidc") {
    setUser(app.as);
    toast(`Now viewing as ${me().name}, ${me().title}.`);
  }
  top();
  nav(app?.id);
  document.title = (app ? app.name + " · " : "") + "Workday Demo Portfolio";
  let content;
  try {
    if (!app) content = home();
    else if (!can(app.needs)) { api(app.id === "payroll" || app.id === "assistant" ? "/approvals" : "/" + (app.id === "security" ? "security/people" : app.id)).catch(() => {}); content = blocked(app); }
    else { main.setAttribute("aria-busy", "true"); content = await app.view(); }
  } catch (e) {
    content = h("div", { class: "stack" }, head("This page didn't load", "Reload to try again."), notice(e.message, "bad"));
  }
  if (run !== current) return;
  main.removeAttribute("aria-busy");
  main.replaceChildren(content);
  if (navigated) { scrollTo(0, 0); main.focus({ preventScroll: true }); }
}
document.addEventListener("rerender", () => render(false));
document.addEventListener("refreshnav", refreshNav);

state.session = await api("/session");
if (state.session.auth === "oidc" && !state.session.personas.length) signIn();
else start();

function start() {
  let saved = null;
  try { saved = sessionStorage.getItem("persona"); } catch { /* storage is optional */ }
  state.user = state.session.personas.some((p) => p.id === saved) ? saved : state.session.personas[0].id;
  addEventListener("hashchange", () => render());
  render();
}
