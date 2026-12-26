import { act, answer, api, badge, h, notice, panel, state, table, toast } from "./shared/lib.js";

const main = document.getElementById("main");
let route = {}, current = 0;
const parse = () => { const [app, tab, screen, rec] = location.hash.slice(2).split("/").map(decodeURIComponent); return { app, tab: tab || "try", screen, rec }; };
const path = (app, tab, screen, rec) => "#/" + [app, tab, screen, rec].filter(Boolean).map(encodeURIComponent).join("/");
const spec = () => state.session.apps.find((a) => a.id === route.app);

function become(id) {
  state.user = id;
  try { sessionStorage.setItem("persona", id); } catch { /* storage is optional */ }
}

async function run(action, values) {
  const reply = await api(`/apps/${route.app}/${action}`, values);
  if (reply.message) toast(reply.message);
  if (reply.go) {
    const next = path(route.app, "try", ...reply.go);
    if (next !== location.hash) { location.hash = next; return; }
  }
  await render(false);
}

// ---- blocks: every example is drawn from the same small set of parts ----
function cell(c) {
  if (Array.isArray(c)) return h("div", { class: "row" }, c.map(cell));
  if (c === null || typeof c !== "object") return c ?? "";
  if (c.go) return h("a", { href: path(route.app, "try", ...c.go) }, c.t);
  if (c.act) return h("button", { class: c.primary && "primary", type: "button", onclick: act(() => run(c.act, c.values)) }, c.t);
  return badge(c.t, c.tone);
}

function field(f) {
  const common = { name: f.name, required: f.required };
  const help = f.help && h("span", { class: "help" }, f.help);
  if (f.type === "checks") return h("fieldset", {}, h("legend", {}, f.label), help, f.options.map(([v, t, on]) => h("label", { class: "checkline" }, h("input", { type: "checkbox", name: f.name, value: v, checked: on !== false, "data-many": "1" }), t)));
  if (f.type === "check") return h("label", { class: "checkline" }, h("input", { type: "checkbox", name: f.name, checked: !!f.value }), f.label);
  const label = f.label + (f.required ? "" : f.label.includes("(") ? "" : " (optional)");
  if (f.type === "select") return h("label", {}, label, help, h("select", common, !f.value && h("option", { value: "" }, "Choose"), f.options.map(([v, t]) => h("option", { value: v, selected: v === f.value }, t))));
  if (f.type === "long") return h("label", {}, label, help, h("textarea", { ...common, maxlength: "600" }, f.value || ""));
  const type = { date: "date", number: "number", money: "text" }[f.type] || "text";
  return h("label", {}, label, help, h("input", { ...common, type, inputmode: f.type === "money" ? "decimal" : null, min: f.type === "money" ? null : f.min == null ? null : String(f.min), max: f.type === "money" || f.max == null ? null : String(f.max), value: f.value == null ? "" : String(f.value) }));
}

function form(b) {
  const send = act(async (e) => {
    const values = { ...b.hidden, ...b.buttons[Number(e.submitter?.value || 0)].values };
    for (const i of e.target.elements) {
      if (!i.name || i.name === "_button") continue;
      if (i.dataset.many) { values[i.name] ||= []; if (i.checked) values[i.name].push(i.value); }
      else values[i.name] = i.type === "checkbox" ? i.checked : i.value;
    }
    await run(b.action, values);
  });
  return panel(b.title, h("form", { class: "stack", onsubmit: send }, b.intro && h("p", { class: "soft" }, b.intro), h("div", { class: "formfields" }, b.fields.map(field)),
    h("div", { class: "row" }, b.buttons.map((x, i) => h("button", { class: x.primary && "primary", name: "_button", value: String(i) }, x.label)))));
}

const BLOCKS = {
  panel: (b) => panel(b.title, h("div", { class: "stack" }, draw(b.blocks))),
  cols: (b) => h("div", { class: "cols " + (b.even ? "even" : "wide") }, h("div", { class: "stack" }, draw(b.left)), h("div", { class: "stack" }, draw(b.right))),
  table: (b) => b.rows.length ? table(b.columns.map((c, i) => ({ ...c, get: (r) => cell(r[i]) })), b.rows) : h("p", { class: "soft" }, b.empty),
  stats: (b) => h("dl", { class: "stats" }, b.items.map((s) => h("div", { class: "panel" }, h("dt", {}, s.label), h("dd", { class: s.tone }, s.value)))),
  notice: (b) => notice(b.text, b.tone),
  text: (b) => h("p", {}, b.text),
  quote: (b) => h("p", { class: "quote" }, b.text),
  facts: (b) => h("dl", { class: "facts" }, b.items.map(([k, v]) => [h("dt", {}, k), h("dd", {}, cell(v))])),
  buttons: (b) => h("div", { class: "row" }, b.items.map(cell)),
  answer: (b) => answer(b.answer, b.title),
  list: (b) => b.items.length ? h("ul", { class: "list" }, b.items.map((i) => h("li", {}, h("button", { class: "item", type: "button", "aria-pressed": String(!!i.current), onclick: () => { location.hash = path(route.app, "try", ...i.go); } },
    h("strong", {}, i.title), i.badge && badge(i.badge, i.tone), h("span", { class: "small soft" }, i.sub))))) : h("p", { class: "soft" }, b.empty),
  steps: (b) => panel(b.title, h("ol", { class: "steps" }, b.items.map((s) => h("li", { class: s.state }, h("div", {}, h("strong", {}, s.name),
    h("div", { class: "small soft" }, [s.who, { done: s.at, open: "waiting since " + s.at, declined: "declined " + s.at, skipped: "skipped", waiting: "not started" }[s.state]].join(", ")), s.note && h("div", { class: "small" }, s.note)))))),
  graph: (b) => h("div", { class: "graph" }, b.levels.map((l) => h("div", { class: "level" }, l.map((s) => h("div", { class: "step " + s.state }, h("b", {}, s.name), h("div", {}, s.text), h("div", { class: "soft" }, s.who)))))),
  meter: (b) => h("div", { class: "meter " + (b.tone ? "low" : "") }, h("div", { class: "line" }, h("strong", {}, b.label), h("span", {}, b.text)), h("div", { class: "track", role: "img", "aria-label": `${b.label}: ${b.text}` }, b.parts.map((p) => {
    const i = h("i", { class: p.held && "held" });
    i.style.width = Math.min(100, p.pct) + "%";
    return i;
  }))),
  form,
};
const draw = (blocks) => blocks.map((b) => BLOCKS[b.b](b));

// ---- design view ----
const col = (label, get) => ({ label, get });
function design(d) {
  return h("div", { class: "stack design" },
    notice(state.session.note, "warn"),
    panel("Data model", h("p", { class: "soft" }, "What the app stores in Extend, and what it only reads from Workday."),
      d.reads.length > 0 && [h("h3", {}, "Read from Workday"), table([col("Data", (r) => r.data), col("How", (r) => r.how)], d.reads)],
      d.objects.map((o) => h("div", { class: "gap" }, h("h3", {}, o.name), h("p", { class: "small soft" }, `${o.about} Secured by ${o.domain}.`),
        table([col("Field", (f) => f.title || f.name), col("Type", (f) => h("span", { class: "code" }, f.rule ? "Derived " + f.type : f.type, f.target && ` → ${f.target}`)), col("Required", (f) => f.required ? "Yes" : ""), col("Notes", (f) => f.rule || f.note)], [...o.fields, ...o.derived])))),
    panel("Screens", table([col("Screen", (s) => h("strong", {}, s.name)), col("Who sees it", (s) => s.for.join(", ")), col("What it does", (s) => s.does)], d.screens)),
    panel("Approvals", d.no_process && h("p", {}, d.no_process), d.processes.map((p) => h("div", { class: "gap" }, h("h3", {}, p.name), h("p", { class: "small soft" }, `Runs on ${p.object}.`),
      table([col("Step", (s) => s.id), col("Type", (s) => s.type), col("What happens", (s) => s.name), col("Who", (s) => s.by), col("Condition", (s) => s.when_text || "Always")], p.steps)))),
    panel("Security", table([col("Domain", (s) => h("strong", {}, s.name)), col("Protects", (s) => s.protects)], d.domains),
      h("div", { class: "gap" }, table([col("Domain", (s) => s.domain), col("Security group", (s) => s.group), col("Access", (s) => badge(s.access === "modify" ? "View and modify" : "View only", s.access === "modify" ? "warn" : "good")), col("Which records", (s) => s.rows)], d.security)),
      h("p", { class: "small soft gap" }, "Anything not listed is refused. The simulation enforces this table.")),
    d.orchestrations.length > 0 && panel("Orchestrations", table([col("Name", (o) => h("strong", {}, o.name)), col("Starts", (o) => o.starts), col("Does", (o) => o.does)], d.orchestrations)),
    h("div", { class: "cols even" }, panel("Checked automatically", h("ul", { class: "checks" }, d.checks.map((c) => h("li", {}, c.rule)))),
      panel("To confirm in a real tenant", h("ul", { class: "bullets" }, d.confirm.map((c) => h("li", {}, c))))));
}

// ---- shell ----
function shell() {
  const reset = h("button", { type: "button", onclick: act(async () => { toast((await api("/reset", {})).message); await render(false); }) }, "Start over");
  document.getElementById("top").replaceChildren(h("a", { class: "brand", href: "#/" }, h("img", { src: "shared/icon.svg", alt: "" }), "Extend examples"),
    h("span", { class: "sim" }, "Simulated. Not Workday, and not connected to it."), h("div", { class: "who" }, reset));
  const link = (a) => h("a", { href: path(a.id), "aria-current": a.id === route.app && "page" }, a.name);
  const nav = document.getElementById("nav");
  nav.replaceChildren(h("h2", {}, "Built on the prototypes"), ...state.session.apps.filter((a) => a.built_from).map(link), h("h2", {}, "New apps"), ...state.session.apps.filter((a) => !a.built_from).map(link));
  const here = nav.querySelector("[aria-current]");
  if (here && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = here.offsetLeft - 16;
}

function home() {
  const cards = (list) => h("div", { class: "cards" }, list.map((a) => h("a", { class: "card", href: path(a.id) }, h("span", { class: "q" }, a.question), h("span", { class: "n" }, a.name), h("span", { class: "soft" }, a.summary), a.built_from && h("span", { class: "small soft" }, `Built on ${a.built_from}`))));
  const old = state.session.apps.filter((a) => a.built_from), fresh = state.session.apps.filter((a) => !a.built_from);
  return h("div", { class: "stack" }, h("div", { class: "head" }, h("h1", {}, "What could you build with Workday Extend?"), h("p", {}, "Each example is a working simulation with the Extend design behind it: data model, screens, approvals and security.")),
    notice(state.session.note, "warn"), h("h2", {}, "Built on the prototypes"), cards(old), h("h2", {}, "New apps"), cards(fresh));
}

async function render(moved = true) {
  const turn = ++current;
  const last = route.app;
  route = parse();
  const app = spec();
  shell();
  document.title = (app ? app.name + " · " : "") + "Extend examples (simulated)";
  let content;
  if (!app) content = home();
  else {
    if ((last && last !== app.id) || !app.people.some((p) => p.id === state.user)) become(app.people[0].id);
    const tab = (id, name) => h("a", { href: path(app.id, id), "aria-current": route.tab === id && "page" }, name);
    const top = [h("div", { class: "head" }, h("div", { class: "title" }, h("h1", {}, app.name), h("span", { class: "sim" }, "Simulated")), h("p", {}, app.summary)),
      h("div", { class: "tabs" }, tab("try", "Try it"), tab("design", "Extend design"))];
    try {
      if (route.tab === "design") content = h("div", { class: "stack" }, top, design(await api(`/apps/${app.id}/design`)));
      else {
        const query = new URLSearchParams(Object.entries({ screen: route.screen, rec: route.rec }).filter(([, v]) => v));
        const pick = (waiting = {}) => h("div", { class: "as", role: "group", "aria-label": "Viewing as" }, app.people.map((p) => h("button", { type: "button", "aria-pressed": String(p.id === state.user), onclick: () => { become(p.id); const base = path(app.id); if (location.hash === base) render(); else location.hash = base; } },
          h("strong", {}, state.session.personas.find((x) => x.id === p.id).name), waiting[p.id] > 0 && h("span", { class: "count", "aria-label": `${waiting[p.id]} waiting` }, waiting[p.id]), h("span", { class: "small soft" }, p.as))));
        try {
          const page = await api(`/apps/${app.id}?${query}`);
          content = h("div", { class: "stack" }, top, pick(page.waiting), page.screens.length > 1 && h("div", { class: "tabs" }, page.screens.map((s) => h("a", { href: path(app.id, "try", s.id), "aria-current": s.id === page.screen && "page" }, s.name))), draw(page.blocks));
        } catch (e) { content = h("div", { class: "stack" }, top, pick(), notice(e.message, "bad")); }
      }
    } catch (e) { content = h("div", { class: "stack" }, top, notice(e.message, "bad")); }
  }
  if (turn !== current) return;
  main.replaceChildren(content);
  if (moved) { scrollTo(0, 0); main.focus({ preventScroll: true }); }
}

state.session = await api("/session");
let saved = null;
try { saved = sessionStorage.getItem("persona"); } catch { /* storage is optional */ }
state.user = state.session.personas.some((p) => p.id === saved) ? saved : state.session.personas[0].id;
addEventListener("hashchange", () => render());
render();
