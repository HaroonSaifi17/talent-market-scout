"use strict";
const $ = (id) => document.getElementById(id);
const form = $("request");
const fields = form.elements;
const fmt = (n) => (n == null ? "—" : n.toLocaleString("en-US", { maximumFractionDigits: 0 }));
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const panel = (s) => '<section class="details">' + s + "</section>";
const btn = (id, text) =>
  '<button class="textlink" data-filter="' + id + '">' + esc(text) + "</button>";
const icons = {
  plus: "M5 12h14M12 5v14",
  close: "M6 6l12 12M18 6 6 18",
  down: "m6 9 6 6 6-6",
  right: "M4 12h16m-6-6 6 6-6 6",
  file: "M5 3h10l4 4v14H5ZM14 3v5h5M9 12h6m-6 4h4",
  book: "M3 5q5-2 9 1 4-3 9-1v14q-5-2-9 1-4-3-9-1ZM12 6v14",
  folder: "M3 6q0-2 2-2h5l3 3h6q2 0 2 2v9q0 2-2 2H5q-2 0-2-2ZM3 10h18",
  play: "M4 10a8 8 0 1 1 1 7M4 4v6h6",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  pin: "M20 10q0 5-8 12-8-7-8-12a8 8 0 1 1 16 0ZM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  calendar: "M4 5h16v16H4ZM8 3v4m8-4v4M4 10h16",
  screen: "M3 4h18v13H3ZM12 17v4M8 21h8",
  bag: "M3 7h18v13H3ZM8 7V4h8v3M3 11q9 5 18 0M12 12v3",
  firm: "M4 21V4h11v17M3 21h18V9h-6M8 8h3M8 12h3M8 16h3",
  wallet: "M20 8H5a2 2 0 0 1 0-4h12v4M3 6v12q0 2 2 2h15V8m0 4h-5v4h5",
  pie: "M10 3a9 9 0 1 0 11 11H10ZM14 3v7h7a9 9 0 0 0-7-7",
  compass: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM7 17l3-7 7-3-3 7Z",
};
function icon(name) {
  return (
    '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="' +
    icons[name] +
    '"/></svg>'
  );
}
document.querySelectorAll("i[data-icon]").forEach((i) => (i.innerHTML = icon(i.dataset.icon)));
const drawer = $("drawer");
let data,
  last,
  ready = {},
  busy = false,
  currentPrompt = null;
const saved = window.savedBriefs;
const shortDate = (s) =>
  new Date(s + "T12:00:00Z").toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
function note() {
  const snapshot = fields.mode.value === "snapshot";
  $("presets").hidden = !snapshot;
  $("data-note").textContent = snapshot
    ? "Explore 14 saved US remote ads. Try a clear role or let Scout clarify “Designer”."
    : !ready.model
      ? "Set OPENAI_API_KEY in .env and restart to enable live search."
      : fields.work.value === "Remote"
        ? "Enter a country for remote eligibility. Live searches use your model credits."
        : ready.local
          ? "Search a city or region using Adzuna. Include the country."
          : "Set both Adzuna credentials in .env for local searches.";
}
function fill(r) {
  for (const [key, value] of Object.entries(r)) {
    if (key === "review") fields.review.checked = value;
    else if (fields[key]) fields[key].value = value;
  }
  note();
}
function modal(title, markup) {
  $("dialog-title").textContent = title;
  $("problem").hidden = true;
  form.hidden = !!markup;
  $("interact").hidden = !markup;
  $("interact").innerHTML = markup || "";
  if (!drawer.open) drawer.showModal();
}
function preset(key) {
  fill({
    mode: "snapshot",
    role: key === "clear" ? "Data Engineer" : "Designer",
    work: "Remote",
    location: "United States",
    currency: "USD",
    review: false,
    level: "",
    days: key === "clear" ? 90 : 30,
    target: 8,
  });
}
function newBrief() {
  if (saved) return;
  currentPrompt = null;
  preset("clear");
  fields.role.value = "";
  fields.days.value = 30;
  if (ready.model) {
    fields.mode.value = "live";
    fields.location.value = "";
    fields.days.value = 30;
    fields.target.value = 20;
    fields.currency.value = "";
  }
  note();
  modal("New market brief");
  fields.role.focus();
}
$("new").onclick = newBrief;
$("about").onclick = () =>
  modal(
    "How Scout works",
    "<p>Scout checks the role and location before searching. A vague request triggers a question. You can also review the titles and dates first.</p><p>Each search counts unique relevant ads. If it falls short, Scout can widen the dates twice by 30 days. The hiring outlook reflects advertised demand only.</p><p>Only complete ranges in one currency contribute to the median. Hourly pay assumes 2,080 hours a year. Select any skill, salary range or finding to check the source ads.</p><p>Sample briefs use historical observations from Himalayas. Run <b>./start</b> from the project to search with the Python agent.</p>",
  );
$("close").onclick = () => drawer.close();
$("repeat").onclick = () => {
  currentPrompt = null;
  fill(data.run_notes.original);
  modal("Run this search again");
};
form.onchange = (e) => {
  if (e.target.name === "mode") {
    if (fields.mode.value === "live") {
      fields.days.value = 30;
      fields.target.value = 20;
      fields.currency.value = "";
    } else preset("clear");
  }
  note();
};
form.onsubmit = (e) => {
  e.preventDefault();
  const request = Object.fromEntries(new FormData(form));
  request.review = fields.review.checked;
  execute({ action: "start", request });
};
function recentBriefs() {
  try {
    const entries = JSON.parse(localStorage.getItem("scoutRecents") || "[]");
    if (!Array.isArray(entries)) return [];
    return entries.filter((item) => typeof item?.id === "string").slice(0, 7);
  } catch {
    // An unreadable cache should never prevent opening the sample briefs.
    return [];
  }
}
function library() {
  const recents = recentBriefs();
  $("recent").hidden = !recents.length;
  $("list").innerHTML = recents
    .map(
      (item) =>
        '<button data-thread="' +
        esc(item.id) +
        '">' +
        icon("file") +
        "<span>" +
        esc(item.role || "Untitled") +
        "<small>" +
        esc(item.place) +
        "</small></span></button>",
    )
    .join("");
}
function highlight(id) {
  document
    .querySelectorAll("[data-thread],[data-sample]")
    .forEach((b) =>
      b.setAttribute("aria-current", String((b.dataset.sample || b.dataset.thread) === id)),
    );
}
async function execute(payload) {
  if (busy) return;
  busy = true;
  $("error").hidden = true;
  const active = payload.action === "start" || payload.action === "resume";
  if (active)
    modal(
      "Running Scout",
      '<p>Checking the request and matching ads. You can review the search passes in Run notes.</p><progress aria-label="Working"></progress>',
    );
  try {
    const response = await fetch("/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.error || "Could not load this search.");
    if (result.thread) localStorage.scoutThread = result.thread;
    else delete localStorage.scoutThread;
    if (result.prompt) ask(result);
    else {
      if (result.thread) {
        const n = result.brief.run_notes.request;
        const list = recentBriefs().filter((x) => x.id !== result.thread);
        list.unshift({ id: result.thread, role: n.role, place: n.location });
        localStorage.setItem("scoutRecents", JSON.stringify(list.slice(0, 7)));
        library();
      }
      drawer.close();
      show(result, result.thread || payload.name);
      window.scrollTo(0, 0);
    }
  } catch (err) {
    if (active) {
      if (currentPrompt && payload.action === "resume") ask(currentPrompt);
      else modal("New market brief");
      $("problem").textContent = err.message;
      $("problem").hidden = false;
    } else {
      $("error").textContent = err.message;
      $("error").hidden = false;
      if (payload.action === "status") {
        delete localStorage.scoutThread;
        $("error").textContent += " Choose a sample or start a new brief.";
      }
    }
  } finally {
    busy = false;
  }
}
function ask(result) {
  currentPrompt = result;
  const p = result.prompt,
    review = p.kind === "review";
  const controls = review
    ? "<p>" +
      esc(p.plan.provider + " search for " + p.request.location + " in " + p.plan.currency) +
      '. You can edit the scope before searching.</p><label>Search titles, separated by commas<input required name="titles" value="' +
      esc(p.plan.titles.join(", ")) +
      '"></label><div class="pair"><label>Days back<input type="number" name="days" min="7" max="90" required value="' +
      p.plan.days +
      '"></label><label>Target ads<input type="number" name="target" min="1" max="300" required value="' +
      p.plan.target +
      '"></label></div><p>Scout may extend the time window twice by 30 days if there are too few matches.</p>'
    : p.questions
        .map(
          (q) =>
            "<label>" +
            esc(q.text) +
            '<input maxlength="100" name="' +
            esc(q.field) +
            '" required></label>',
        )
        .join("");
  modal(
    review ? "Review the search plan" : "Clarify your request",
    '<form id="answer">' +
      controls +
      '<button class="primary">' +
      (review ? "Approve and search" : "Continue") +
      icon("right") +
      "</button></form><p>Paused on thread " +
      esc(result.thread.slice(0, 8)) +
      ". Refreshing keeps your place.</p>",
  );
  $("answer").onsubmit = (e) => {
    e.preventDefault();
    const reply = Object.fromEntries(new FormData(e.target));
    if (review) reply.titles = reply.titles.split(",").map((t) => t.trim());
    execute({ action: "resume", thread: result.thread, reply });
  };
  $("answer").querySelector("input").focus();
}
function show(result, id) {
  last = result;
  data = result.brief;
  currentPrompt = null;
  $("result").hidden = false;
  const run = data.run_notes,
    r = run.request,
    pressure = data.hiring_outlook,
    level = ["Favourable", "Competitive", "Hard to fill"].indexOf(pressure.label) + 1;
  $("heading").textContent = r.role;
  $("print-info").textContent =
    run.plan.provider + "  /  " + (r.mode === "snapshot" ? "Historical sample" : "Market brief");
  $("edition").textContent = run.request.mode === "snapshot" ? "Historical sample" : "Market brief";
  $("outlook").innerHTML =
    '<button class="outlook" data-tab="history" title="' +
    esc(pressure.reason) +
    '"><i>' +
    [1, 2, 3].map((i) => '<em class="' + (i > level ? "dim" : "") + '"></em>').join("") +
    "</i>" +
    esc(pressure.label) +
    "</button>";
  $("meta").innerHTML = [
    ["pin", r.location],
    ["screen", r.work],
    ["bag", r.level],
    ["calendar", run.plan.days + " days to " + shortDate(run.as_of)],
  ]
    .filter((x) => x[1])
    .map(([name, s]) => "<span>" + icon(name) + esc(s) + "</span>")
    .join("");
  $("count").textContent = data.demand.count;
  highlight(id);
  render("overview");
}
function stat(name, label, value, note, filter) {
  return (
    '<button class="stat" data-filter="' +
    filter +
    '"><span>' +
    icon(name) +
    esc(label) +
    "</span><strong>" +
    esc(value) +
    "</strong><small>" +
    esc(note) +
    "</small></button>"
  );
}
function plot() {
  const c = data.compensation;
  const rows = data.evidence
    .filter((r) => r.pay.annual_midpoint != null)
    .sort((a, b) => b.pay.annual_midpoint - a.pay.annual_midpoint);
  if (!rows.length) return '<p class="hint">No complete ranges in the selected currency.</p>';
  const all = rows.map((r) => {
    const factor = (2 * r.pay.annual_midpoint) / (r.pay.low + r.pay.high);
    return { r, l: factor * r.pay.low, h: factor * r.pay.high };
  });
  const min = Math.min(...all.map((x) => x.l)),
    max = Math.max(...all.map((x) => x.h)),
    pad = Math.max(max - min, max * 0.1);
  const pow = Math.pow(10, Math.floor(Math.log10(pad / 4))),
    step = Math.ceil(pad / 4 / pow) * pow;
  const low = Math.max(0, Math.floor(min / step) * step),
    high = Math.max(low + step, Math.ceil(max / step) * step);
  const ticks = Math.max(1, Math.round((high - low) / step));
  const at = (x) => (100 * (x - low)) / (high - low || 1);
  const tick = (x) =>
    x >= 1e6 ? +(x / 1e6).toFixed(2) + "m" : x >= 1000 ? +(x / 1000).toFixed(1) + "k" : fmt(x);
  const shortlist =
    all.length <= 6
      ? all
      : Array.from({ length: 6 }, (_, i) => all[Math.round((i * (all.length - 1)) / 5)]);
  return (
    '<p class="hint">' +
    (rows.length > 6
      ? "6 of " + rows.length + " ranges by midpoint"
      : "Annualized ranges by employer") +
    " in " +
    esc(c.currency) +
    '</p><div class="plot" style="--ticks:' +
    ticks +
    ";--marker:" +
    at(c.median) +
    '%">' +
    shortlist
      .map(({ r, l, h }) => {
        const info = esc((r.employer || "Undisclosed") + " · " + fmt(l) + " – " + fmt(h));
        return (
          '<button class="range" title="' +
          info +
          '" aria-label="' +
          info +
          '" data-filter="row' +
          r.id +
          '"><span>' +
          esc(r.employer || "Undisclosed") +
          '</span><span class="ruler"><i style="left:' +
          at(l) +
          "%;width:" +
          (at(h) - at(l)) +
          '%"><b></b></i></span></button>'
        );
      })
      .join("") +
    '<div class="axis"><span>' +
    Array.from(
      { length: ticks + 1 },
      (_, i) => "<b>" + tick(low + ((high - low) * i) / ticks) + "</b>",
    ).join("") +
    '</span></div></div><div class="legend"><span>Ad range</span><span>Midpoint</span><span>Median</span></div>'
  );
}
function overview() {
  const { demand: d, compensation: c, recommendations: r, hiring_outlook: h, run_notes: n } = data;
  const band = r.salary_band;
  const cash = (v) => (v == null ? "—" : (c.currency === "USD" ? "$" : "") + fmt(v));
  const top = data.skills
    .slice(0, 5)
    .map(
      (s, i) =>
        '<button class="skill" data-filter="s' +
        i +
        '" title="' +
        esc(s.name) +
        '"><span>' +
        esc(s.name) +
        '</span><span class="track"><i style="width:' +
        (100 * s.count) / d.count +
        '%"></i></span><span>' +
        s.count +
        "/" +
        d.count +
        "</span></button>",
    )
    .join("");
  const warnings = n.rounds.filter((x) => x.error).map((x) => x.error);
  if (d.count < n.plan.target)
    warnings.push(
      "Found " +
        d.count +
        " of " +
        n.plan.target +
        " requested ads. Treat these estimates as directional.",
    );
  if (n.assumptions.some((x) => x.includes("failed twice")))
    warnings.push("Some matches use a fallback. Check run notes.");
  const recent = d.recent_ids.length;
  const stats =
    stat("bag", "Matching ads", d.count, recent + " in the last 7 days", "all") +
    stat("firm", "Employers", d.employers.length, "Across matching ads", "all") +
    stat("wallet", "Median pay", cash(c.median), c.currency + " per year", "paid") +
    stat(
      "pie",
      "Pay disclosed",
      c.disclosure_pct == null ? "—" : c.disclosure_pct + "%",
      c.disclosed_ids.length + " of " + d.count + " ads",
      "disclosed",
    );
  return (
    warnings.map((t) => '<div class="warn">' + esc(t) + "</div>").join("") +
    '<div class="stats">' +
    stats +
    '</div><div class="figures"><section><h3>Salary ranges</h3>' +
    plot() +
    btn("paid", "View " + c.comparable_ids.length + " comparable ads") +
    '</section><section><h3>Most requested skills</h3><p class="hint">Counted once per ad</p><div class="skills">' +
    (top || "<p>No skills verified.</p>") +
    "</div>" +
    btn("all", "View source postings") +
    "</section></div>" +
    '<section class="recommend">' +
    icon("compass") +
    "<div><h3>What to put in the job ad</h3><p>Use <b>" +
    esc(r.title) +
    "</b>" +
    (r.skills.length ? " and lead with <b>" + esc(r.skills.join(", ")) + "</b>" : "") +
    ". " +
    (band
      ? "The middle half of observed midpoints spans <b>" +
        esc(cash(band.low)) +
        " to " +
        esc(cash(band.high)) +
        " " +
        esc(c.currency) +
        "</b>. "
      : "") +
    esc(r.action) +
    "</p><p>" +
    esc(h.reason) +
    '</p></div></section><h3>Findings</h3><p class="hint">Select a finding to see the ads behind it.</p>' +
    data.insights
      .map(
        (s, i) =>
          '<button class="finding" data-filter="i' +
          i +
          '"><span>' +
          esc(s.text) +
          '</span><span class="badge ' +
          s.confidence.toLowerCase() +
          '">' +
          s.confidence +
          " · n=" +
          s.n +
          "</span></button>",
      )
      .join("")
  );
}
function sources(filter) {
  let ids,
    label = "All postings";
  if (filter === "disclosed") {
    ids = data.compensation.disclosed_ids;
    label = "Disclosed pay";
  }
  if (filter?.startsWith("row")) {
    ids = [filter.slice(3)];
    label = "Source posting";
  }
  if (filter === "paid") {
    ids = data.compensation.comparable_ids;
    label = "Comparable pay";
  }
  if (filter?.startsWith("s")) {
    const skill = data.skills[+filter.slice(1)];
    ids = skill.ids;
    label = skill.name;
  }
  if (filter?.startsWith("i")) {
    const insight = data.insights[+filter.slice(1)];
    ids = insight.ids;
    label = insight.topic;
  }
  const rows = data.evidence.filter((r) => !ids || ids.includes(r.id));
  return panel(
    '<div class="flex"><h3>' +
      esc(label) +
      " (" +
      rows.length +
      ")</h3>" +
      (ids ? btn("all", "Show all") : "") +
      "</div>" +
      rows
        .map((r) => {
          const p = r.pay;
          const observed = p.disclosed
            ? esc(p.currency) +
              " " +
              (p.low && p.high
                ? fmt(p.low) + " – " + fmt(p.high)
                : p.low
                  ? "from " + fmt(p.low)
                  : "up to " + fmt(p.high)) +
              " " +
              esc(p.period)
            : "No observed pay";
          const source =
            data.run_notes.plan.provider === "Adzuna"
              ? '<a style="display:inline-block;min-width:116px;font-size:23px" href="https://www.adzuna.co.uk/">Adzuna</a>'
              : "";
          return (
            '<div class="source"><small>' +
            esc(r.date + " · " + data.run_notes.plan.provider + " · " + r.id) +
            "</small><br>" +
            source +
            '<a target="_blank" rel="noopener noreferrer" href="' +
            esc(r.url) +
            '">' +
            esc((r.employer || "Employer undisclosed") + " · " + r.title) +
            " ↗</a>" +
            "<p>" +
            esc(r.location) +
            "</p><p>" +
            observed +
            (p.disclosed
              ? " · " +
                (p.excluded
                  ? '<b class="badge low">' + esc(p.excluded) + "</b>"
                  : "Annual midpoint " + fmt(p.annual_midpoint))
              : "") +
            '</p><p class="hint">' +
            esc(r.skills.join(" · ")) +
            "</p></div>"
          );
        })
        .join("") +
      (!rows.length ? "<p>No supporting ads in this sample.</p>" : ""),
  );
}

function runHistory() {
  const n = data.run_notes;
  const answers = n.questions
    .map(
      (q) =>
        '<div class="reply"><span>' + esc(q.question) + "</span><b>" + esc(q.answer) + "</b></div>",
    )
    .join("");
  let cumulative = 0;
  const passes = n.rounds
    .map((r) => {
      cumulative += r.accepted;
      return (
        '<section class="pass"><div class="flex"><b>Pass ' +
        r.number +
        "</b><small>" +
        r.days +
        " days</small></div><strong>+" +
        r.accepted +
        ' <span>new matches</span></strong><div class="track"><i style="width:' +
        Math.min((cumulative / n.plan.target) * 100, 100) +
        '%"></i></div><small>' +
        cumulative +
        " of " +
        n.plan.target +
        " target ads</small><p>" +
        r.received +
        " returned, " +
        r.duplicates +
        " duplicates, " +
        r.outside_window +
        " outside the window, " +
        r.invalid +
        " invalid.</p><details><summary>Queries and pages</summary><p>" +
        esc(r.calls.join(" / ")) +
        "</p></details>" +
        (r.error ? '<p class="warn">' + esc(r.error) + "</p>" : "") +
        "</section>"
      );
    })
    .join("");
  return panel(
    "<h3>Search passes</h3><p>" +
      esc(data.hiring_outlook.reason) +
      '</p><div class="passes">' +
      passes +
      "</div><h3>Screening</h3><p>" +
      n.postings_analysed +
      " screened · " +
      data.demand.count +
      " matched · " +
      (n.postings_analysed - data.demand.count) +
      " excluded during relevance checks" +
      "</p><h3>Hiring request</h3><p>" +
      esc([n.original.role, n.original.location].join(", ")) +
      "</p>" +
      (answers || "<p>No clarification needed.</p>") +
      "<h3>Search plan</h3><p>" +
      esc(n.plan.provider + " · " + n.plan.titles.join(", ") + " · " + n.plan.currency) +
      "</p><h3>Assumptions</h3>" +
      n.assumptions.map((t) => '<p class="note">' + esc(t) + "</p>").join(""),
  );
}
function render(tab, filter) {
  document.querySelectorAll("[data-tab]").forEach((el) => {
    el.classList.toggle("on", el.dataset.tab === tab);
    el.setAttribute("aria-pressed", String(el.dataset.tab === tab));
  });
  $("body").innerHTML =
    tab === "overview" ? overview() : tab === "sources" ? sources(filter) : runHistory();
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  const { sample, tab, filter, thread, preset: choice } = b.dataset;
  if (choice) preset(choice);
  if (thread) execute({ action: "status", thread });
  if (sample) {
    if (saved) show(saved[sample], sample);
    else execute({ action: "sample", name: sample });
  }
  if (tab) render(tab);
  if (filter) {
    render("sources", filter);
    document.querySelector("nav").scrollIntoView({ block: "nearest" });
  }
  if ($("exports").open) $("exports").open = false;
});
function download(extension, text) {
  const url = URL.createObjectURL(
    new Blob([text], { type: extension === "json" ? "application/json" : "text/markdown" }),
  );
  const a = document.createElement("a");
  a.href = url;
  const title = data.run_notes.request.role.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  a.download = "scout-" + title + "-" + data.run_notes.as_of + "." + extension;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
$("md").onclick = () => download("md", last.markdown);
$("json").onclick = () => download("json", JSON.stringify(data, null, 2));
$("print").onclick = () => window.print();
if (saved) {
  $("new").hidden = true;
  $("repeat").hidden = true;
  $("viewer").hidden = false;
  $("watch").hidden = false;
  $("status").textContent = "Sample viewer";
  show(saved.clear, "clear");
} else {
  document.addEventListener("keydown", (e) => {
    if (!drawer.open && e.key === "n" && !e.ctrlKey && !e.altKey && !e.metaKey) {
      e.preventDefault();
      newBrief();
    }
  });
  fetch("/ready")
    .then((r) => r.json())
    .then((info) => {
      ready = info;
      $("status").textContent = info.model ? "Model configured" : "Sample mode";
      note();
    })
    .catch(note);
  library();
  execute(
    localStorage.scoutThread
      ? { action: "status", thread: localStorage.scoutThread }
      : { action: "sample", name: "clear" },
  );
}
