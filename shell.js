import { kingSvg } from "./king.js";
// The frame around the pages: five sections, their start pages, titles, icons, the theme, and "tidy", which keeps pages calm.
export const SECTIONS = {
  home: { label: "Home", roots: [["home", "Home"]], tabs: [["home"]] },
  games: { label: "Games", roots: [["mygames", "My games"], ["report", "Insights"]], tabs: [["mygames"], ["report"], ["games"], ["review"], ["weak"], ["patterns"], ["compare"]] },
  train: { label: "Train", roots: [["trainhub", "Train"]], tabs: [["trainhub"], ["learn"], ["training"], ["puzzles"], ["practice"], ["endgames"], ["test"], ["board"], ["notebook"]] },
  openings: { label: "Openings", roots: [["openings", "Library"], ["repertoire", "My repertoire"]], tabs: [["openings"], ["repertoire"]] },
  me: { label: "Me", roots: [["me", "Me"]], tabs: [["me"], ["account"], ["profile"], ["results"], ["log"], ["players"]] },
};
export const TITLES = { home: "Chess Coach", trainhub: "Train", me: "Me", account: "Profile and accounts", log: "Backup and logbook", games: "Add games", mygames: "Games", review: "Coach reviews", report: "Insights", compare: "Compare", players: "Players", weak: "Weak points", patterns: "Patterns", learn: "Lessons", training: "Training plan", puzzles: "Puzzles", endgames: "Endgames",
  board: "Analysis board", notebook: "Notebook", test: "Thinking test", results: "Test results", profile: "My playing style", practice: "Themes", openings: "Openings", repertoire: "My repertoire" };
export const PARENT = { games: "mygames", review: "mygames", weak: "report", patterns: "report", compare: "report" };
export const ICONS = {
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9v12h14V9"/><path d="M10 21v-6h4v6"/>',
  games: '<path d="M4 4h16v16H4z"/><path d="M4 12h16M12 4v16"/><path d="M4 4h8v8H4zM12 12h8v8h-8z" fill="currentColor" stroke="none" opacity=".85"/>',
  analyse: '<path d="M3 21h18"/><path d="M6 17V11"/><path d="M11 17V5"/><path d="M16 17v-8"/>',
  train: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2"/>',
  test: '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 9.5v4l2.6 1.6"/><path d="M9.5 2.5h5"/><path d="M12 2.5V6"/>',
  openings: '<path d="M2.500 5.500C5.500 4 9 4 12 5.800c3-1.800 6.500-1.800 9.500-.3v13.700c-3-1.500-6.500-1.500-9.500.3-3-1.800-6.500-1.800-9.500-.3z"/><path d="M12 5.800v13.700"/>',
  me: '<circle cx="12" cy="8" r="4"/><path d="M4 21c.5-4.500 3.500-7 8-7s7.500 2.500 8 7"/>',
  puzzle: '<path d="M8 3h4a2 2 0 1 1 4 0h3v5a2 2 0 1 0 0 4v5h-5a2 2 0 1 0-4 0H5v-5a2 2 0 1 0 0-4V3z"/>',
  king: '<path d="M12 2v5M9.500 4.500h5"/><path d="M7 21h10"/><path d="M8 18h8l1-7c-2-2-8-2-10 0z"/>',
  patterns: '<path d="M4 7h11l-3-3M20 17H9l3 3"/><path d="M4 12h16" stroke-dasharray="2 3"/>',
  learn: '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11.500V17c3 2.500 9 2.500 12 0v-5.500"/>',
  play: '<path d="M7 4l13 8-13 8z"/>',
  plan: '<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M8 3v4M16 3v4M4 10h16M8 15l2.500 2.500L16 13"/>',
  board: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18M15 3v18M3 9h18M3 15h18"/>',
  notebook: '<path d="M6 3h13v18H6z"/><path d="M3 7h4M3 12h4M3 17h4M10 8h6M10 12h6"/>',
  weak: '<path d="M12 3l9.500 17h-19z"/><path d="M12 10v4.500M12 17.300v.2"/>',
  compare: '<path d="M7 20V9M12 20V4M17 20v-8"/><path d="M4 20h16"/>',
};
const svg = (k) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[k]}</svg>`;
export const tile = (go, ic, title, sub) => `<button class="tile t-${ic}" data-go="${go}"><span class="tic">${svg(ic)}</span><b>${title}</b><small>${sub}</small></button>`;
export const rowLink = (go, title, sub) => `<button class="rowlink" data-go="${go}"><span><b>${title}</b><small>${sub}</small></span><i>›</i></button>`;

// ---------- light, dark or automatic
const TKEY = "chesscoach.theme";
export const themePref = () => { try { return localStorage.getItem(TKEY) || "auto"; } catch { return "auto"; } };
export const setThemePref = (v) => { try { localStorage.setItem(TKEY, v); } catch { /* private mode */ } };
export function applyTheme() {
  const t = themePref(), dark = t === "dark" || (t === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  const walk = (rules) => { for (const r of rules) { if (!r.media) continue; r.__m ??= r.media.mediaText; const m = /prefers-color-scheme: (dark|light)/.exec(r.__m); if (m) r.media.mediaText = t === "auto" ? r.__m : m[1] === t ? "all" : "not all"; } };
  for (const s of document.styleSheets) { try { walk(s.cssRules); } catch { /* another origin */ } }
}
globalThis.matchMedia?.("(prefers-color-scheme: dark)").addEventListener?.("change", applyTheme);

// ---------- tidy: long explanations go behind one tap, and a page doesn't say its own title twice
const plain = (t) => String(t || "").toLowerCase().replace(/[^a-z]/g, "");
export function tidy(root, title) {
  if (!root || root.querySelector(".rv-app")) return;
  const h = root.querySelector(".card h2"); if (h && !h.dataset.t) { h.dataset.t = 1; const a = plain(h.textContent), b = plain(title); if (a && b && (a === b || a.startsWith(b) || (b.startsWith(a) && a.length > 4))) h.classList.add("same"); }
  for (const p of root.querySelectorAll("p")) {
    if (p.dataset.t || p.closest("details, .feedback, .hero, .rv, .lb, .insh, .ltext, .oplist, .ptask, .binfo, .coachbox, [data-keep]")) continue;
    const n = p.textContent.trim().length, quiet = p.matches(".muted, .small");
    if (p.id || p.querySelector("button, input, select, [id]") || n < (quiet ? 140 : 230)) continue;
    p.dataset.t = 1;
    const prev = p.previousElementSibling; if (prev?.matches("details.how")) { prev.append(p); continue; }
    const one = p.closest(".card")?.querySelector("details.how"); if (one) { one.append(p); continue; }
    const d = document.createElement("details"); d.className = "how"; d.innerHTML = "<summary>How this works</summary>"; p.before(d); d.append(p); const hw = d.previousElementSibling; if (hw?.matches("h2, h3") && /^how /i.test(hw.textContent)) hw.classList.add("same");
  }
  // points with a long explanation open one at a time
  for (const x of root.querySelectorAll(".list-item.weak, .list-item.strong")) {
    if (x.dataset.t || x.closest("details:not(.more)") || x.matches(".errrow") || x.textContent.length < 170) continue; x.dataset.t = 1;
    const b = x.querySelector(":scope > b, :scope > div > b"); if (!b || b.parentElement !== x) continue;
    const d = document.createElement("details"), s = document.createElement("summary"); d.className = x.className + " acc"; s.append(b); d.append(s, ...x.childNodes); x.replaceWith(d);
  }
}

// a page inside a page (one game, one opening, one lesson): its own title and a back arrow instead of the tabs
export function subPage(title, onBack) {
  const $ = (q) => document.querySelector(q), b = $("#backBtn"); document.body.classList.remove("is-root"); $("#tabs").innerHTML = "";
  $("#barTitle").textContent = title; const pt = $("#pageTitle"); if (pt) pt.textContent = title; b.hidden = false; b.onclick = onBack;
}

// what each training theme is about, in a few words
export const THEME_ABOUT = { "Attack & mate": "Finish an attack", Defence: "See the threat in time", Calculation: "See a few moves further", Sacrifice: "Give something to win more", "Quiet moves": "Calm moves, no capture or check", Endgame: "Win what is winning", initiative: "Keep your opponent busy", prophylaxis: "Block ideas before they happen", coordination: "Get your pieces working together", space: "Take room in the centre", structure: "Aim at weak pawns and squares", technique: "Trade the right pieces", kingsafety: "Keep your king out of trouble", style: "Which moves do you like?", "Deep calculation": "Long lines, one good move each time" };

globalThis.ccKing = "king/";      // where the pictures of the king are (king.js)
// the king says one thing at the top of a page
export const kingSays = (html, mood = "calm", side = "white") => `<section class="kingsays"><div class="ks-king">${kingSvg(side, mood)}</div><div class="ks-bub">${html}</div></section>`;

// a small portrait next to a task
export const kingFace = () => `<span class="kface" aria-hidden="true"><img src="king/face.webp" alt="" width="50" height="50"></span>`;
// have the faces of the review ready, so he changes without a flicker
setTimeout(() => { if (globalThis.Image) for (const k of ["explain", "thumb", "wonder", "warning", "shocked", "wink", "idea", "stern", "sad", "trophy", "clap", "think"]) new Image().src = `king/${k}.webp`; }, 4000).unref?.();
