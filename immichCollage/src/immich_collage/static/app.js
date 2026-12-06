import { bestLayout } from "./layout.js";

const layers = [document.getElementById("a"), document.getElementById("b")];
const captionEl = document.getElementById("caption");
const messageEl = document.getElementById("message");
const infoEl = document.getElementById("info");
const pinned = new URLSearchParams(location.search).get("profile");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const SWIPE_PX = 50; // horizontal movement that counts as a swipe
const MOVE_PX = 10; // less than this is a tap or a long-press, not a drag
const LONG_PRESS_MS = 800;
const POLL_MS = 5 * 60 * 1000; // looks for a new day's set (local, cheap)

const state = {
  interval: 30, // seconds per collage
  pause: 60, // seconds auto-advance waits after a manual step
  zone: 15, // percent of the width of the tap areas at the left and right edge
  showCaption: true,
  profileNames: [],
  collages: [], // the day's collages (of the pinned profile, if any)
  order: [], // indexes into collages: the order they are shown in
  pos: -1, // position in order
  version: null,
  complete: false, // the day's set is fully built (not just partly)
  current: null,
  active: 0, // which of the two layers is visible
  nextAt: Infinity, // when the timer advances on its own
  busy: false,
  flagError: null, // why the last flag could not be saved
};

// All URLs are relative: behind Home Assistant's ingress the path prefix is dynamic.
async function getJson(url) {
  const r = await fetch(url);
  const body = await r.json().catch(() => ({}));
  return { status: r.status, ok: r.ok, body };
}

function preload(url) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = img.onerror = () => resolve(img);
    img.src = url;
  });
}
const preloadCollage = (c) => Promise.all(c.photos.map((p) => preload(p.url)));

function shuffled(n, first) {
  const a = Array.from({ length: n }, (_, i) => i);
  for (let i = n - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  if (first !== undefined && first >= 0) {
    a.splice(a.indexOf(first), 1);
    a.unshift(first);
  }
  return a;
}

const keyOf = (c) => c.photos.map((p) => p.id).join();

// -- rendering ---------------------------------------------------------------------------
function render(layer, collage) {
  const aspect = innerWidth / innerHeight;
  const seed = collage.seed ?? (collage.seed = Math.floor(Math.random() * 2 ** 31));
  const rects = bestLayout(collage.photos.map((p) => p.ratio), aspect, seed);
  layer.replaceChildren(
    ...collage.photos.map((photo, i) => {
      const r = rects[i];
      const tile = document.createElement("div");
      tile.className = "tile";
      Object.assign(tile.style, {
        left: `${r.x * 100}%`, top: `${r.y * 100}%`, width: `${r.w * 100}%`, height: `${r.h * 100}%`,
      });
      const img = document.createElement("img");
      img.src = photo.url;
      img.alt = "";
      if (photo.focus) img.style.objectPosition = `${photo.focus.x}% ${photo.focus.y}%`;
      tile.append(img);
      return tile;
    }),
  );
}

function caption(collage) {
  const parts = [];
  if (collage.years_ago > 0) {
    parts.push(new Intl.RelativeTimeFormat(navigator.language, { numeric: "always" }).format(-collage.years_ago, "year"));
  }
  if (collage.date_from) {
    // Month and year only: the photos can come from different days. A range if they span months.
    const at = (iso) => new Date(iso + "T12:00:00");
    const format = new Intl.DateTimeFormat(navigator.language, { month: "short", year: "numeric" });
    parts.push(format.formatRange(at(collage.date_from), at(collage.date_to)));
  }
  return parts.join(" · ");
}

async function show(collage) {
  await preloadCollage(collage);
  const next = 1 - state.active;
  render(layers[next], collage);
  layers[next].classList.add("visible");
  layers[state.active].classList.remove("visible");
  state.active = next;
  state.current = collage;
  captionEl.textContent = state.showCaption ? caption(collage) : "";
  messageEl.textContent = "";
  if (!infoEl.hidden) buildInfo(); // the overlay is open: show this collage's photos
}

// -- stepping ----------------------------------------------------------------------------
function neighbour(delta) {
  const n = state.order.length;
  return state.collages[state.order[(state.pos + delta + n) % n]];
}

// delta: +1 next, -1 back. manual: the viewer asked, so the timer waits longer.
async function step(delta, manual) {
  const n = state.order.length;
  if (!n || state.busy) return;
  state.busy = true;
  try {
    let pos = state.pos + delta;
    if (pos >= n) {
      // End of the pass: a new random order, not starting with the one just shown.
      const last = state.order[n - 1];
      state.order = shuffled(n);
      if (n > 1 && state.order[0] === last) state.order.push(state.order.shift());
      pos = 0;
    } else if (pos < 0) {
      pos = n - 1;
    }
    state.pos = pos;
    await show(state.collages[state.order[pos]]);
    state.nextAt = Date.now() + (manual ? state.pause : state.interval) * 1000;
    if (n > 1) {
      // Keep the neighbours in the browser cache so stepping is instant.
      preloadCollage(neighbour(1));
      preloadCollage(neighbour(-1));
    }
  } finally {
    state.busy = false;
  }
}

setInterval(() => {
  if (Date.now() >= state.nextAt) step(1, false);
}, 500);

// -- the day's collages ------------------------------------------------------------------
function setCollages(day) {
  const wanted = pinned && pinned.toLowerCase();
  const collages = day.collages.filter((c) => !wanted || c.profile.toLowerCase() === wanted);
  state.version = day.version;
  state.complete = day.complete !== false;
  if (!collages.length) {
    messageEl.textContent = pinned ? `No collages for the profile "${pinned}" today.` : "No collages today.";
    return;
  }
  const shownKey = state.current && keyOf(state.current);
  const same = shownKey ? collages.findIndex((c) => keyOf(c) === shownKey) : -1;
  const first = state.collages.length === 0;
  state.collages = collages;
  state.order = shuffled(collages.length, same);
  if (same >= 0) {
    state.pos = 0; // the collage on screen stays first; the timer carries on
  } else if (first) {
    state.pos = -1; // nothing shown yet: the next step shows the first one
    step(1, false);
  } else {
    state.pos = -1; // a new day's set: continue with it at the next step
  }
  if (day.stale) console.warn("Showing yesterday's collages: today's could not be built");
}

async function loadDay() {
  const query = state.version ? `?have=${encodeURIComponent(state.version)}` : "";
  try {
    const { status, body } = await getJson(`api/day${query}`);
    if (status === 202) {
      if (!state.collages.length) {
        const progress = body.total ? ` (${body.done}/${body.total})` : "";
        messageEl.textContent = body.error
          ? `Could not prepare today's collages: ${body.error}`
          : `Preparing today's collages${progress}…`;
      }
      return false;
    }
    if (body.collages) setCollages(body);
    return state.complete;
  } catch (error) {
    if (!state.collages.length) messageEl.textContent = error.message;
    return false;
  }
}

// -- long-press: the address for wallpanel -------------------------------------------------
// In Home Assistant the page's own path is the ingress path, /api/hassio_ingress/<token>/.
function buildInfo() {
  const path = location.pathname.endsWith("/") ? location.pathname : location.pathname + "/";
  const add = (tag, text) => {
    const el = document.createElement(tag);
    el.textContent = text;
    infoEl.append(el);
  };
  infoEl.replaceChildren();
  if (state.current) buildFlags(add);
  add("h2", "Address for wallpanel");
  add("h3", "Add this to your wallpanel configuration");
  add("code", `image_url: "iframe+${path}"`);
  add("p", "Wallpanel needs iframe_interaction: true for tapping and swiping to reach this page. Tap the middle of the page to leave the screensaver.");
  if (!path.startsWith("/api/hassio_ingress/")) {
    add("p", "This page is not opened through Home Assistant, so this is its local address.");
  }
  if (state.profileNames.length > 1) {
    add("h3", "To show one profile only");
    for (const name of state.profileNames) {
      add("code", `image_url: "iframe+${path}?profile=${encodeURIComponent(name)}"`);
    }
  }
  add("p", "Tap anywhere to close.");
}

function buildFlags(add) {
  const collage = state.current;
  add("h2", `Photos in this collage (profile ${collage.profile})`);
  const row = document.createElement("div");
  row.className = "thumbs";
  for (const photo of collage.photos) {
    const cell = document.createElement("div");
    cell.className = "thumb";
    const img = document.createElement("img");
    img.src = photo.url;
    img.alt = "";
    const buttons = document.createElement("div");
    buttons.className = "flags";
    buttons.append(
      flagButton("ban", "✕", "Never show this photo again", photo),
      flagButton("exclude", "?", `Does not belong in the profile ${collage.profile}`, photo),
    );
    cell.append(img, buttons);
    row.append(cell);
  }
  infoEl.append(row);
  add("p", `✕ never show this photo again. ? it doesn't belong in "${collage.profile}": that profile won't use it again, others still can.`);
  if (state.flagError) add("p", `Could not save: ${state.flagError}`);
}

function flagButton(kind, label, title, photo) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = `flag ${kind}`;
  b.textContent = label;
  b.title = title;
  b.setAttribute("aria-label", title);
  b.addEventListener("click", () => flag(photo, kind));
  return b;
}

// Flag a photo of the collage on screen: the server remembers it and removes it from the day's
// cached collages; here it disappears from the frame at once.
async function flag(photo, kind) {
  const collage = state.current;
  if (!collage) return;
  state.flagError = null;
  try {
    const r = await fetch("api/flag", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ id: photo.id, kind, profile: collage.profile }),
    });
    if (!r.ok) {
      const body = await r.json().catch(() => ({}));
      throw new Error(body.detail || `HTTP ${r.status}`);
    }
  } catch (error) {
    state.flagError = error.message;
    buildInfo();
    return;
  }
  collage.photos = collage.photos.filter((p) => p.id !== photo.id);
  await loadDay(); // the server's set no longer has the photo; the collage on screen is kept
  if (collage.photos.length) {
    render(layers[state.active], collage);
    buildInfo();
  } else {
    infoEl.hidden = true;
    state.current = null;
    await step(1, false); // nothing left of this collage: on to the next
  }
}

function toggleInfo() {
  if (infoEl.hidden) buildInfo();
  infoEl.hidden = !infoEl.hidden;
}

// -- leaving the screensaver ---------------------------------------------------------------
// Touches on this page never reach wallpanel, so a tap in the middle asks it to stop itself with
// the stopScreensaver() function it documents for JavaScript. That works because the page is
// served from Home Assistant's own address; anywhere else (the page opened on its own, a sandboxed
// frame) there is no wallpanel to ask and nothing happens.
function leaveScreensaver() {
  try {
    if (window.parent === window) return false;
    const wallpanel = window.parent.document
      .querySelector("home-assistant").shadowRoot
      .querySelector("home-assistant-main").shadowRoot
      .querySelector("wallpanel-view");
    wallpanel.stopScreensaver();
    return true;
  } catch (error) {
    console.warn("Could not ask wallpanel to stop the screensaver:", error.message);
    return false;
  }
}

// -- gestures: tap the left/right edge strips, swipe, long-press; a tap on the date label opens the info -------------------------------------
let touch = null;

addEventListener("pointerdown", (e) => {
  if (!e.isPrimary || (e.target.closest && e.target.closest("button, #caption"))) return;
  touch = { x: e.clientX, y: e.clientY, dx: 0, dy: 0, long: false, timer: null };
  touch.timer = setTimeout(() => {
    if (touch && Math.hypot(touch.dx, touch.dy) < MOVE_PX) {
      touch.long = true;
      toggleInfo();
    }
  }, LONG_PRESS_MS);
});

addEventListener("pointermove", (e) => {
  if (!touch || !e.isPrimary) return;
  touch.dx = e.clientX - touch.x;
  touch.dy = e.clientY - touch.y;
});

captionEl.addEventListener("click", toggleInfo);

addEventListener("pointercancel", () => {
  if (touch) clearTimeout(touch.timer);
  touch = null;
});

addEventListener("pointerup", (e) => {
  if (!touch || !e.isPrimary) return;
  const t = touch;
  touch = null;
  clearTimeout(t.timer);
  if (t.long) return; // the long-press already opened the overlay
  if (!infoEl.hidden) {
    infoEl.hidden = true; // any tap closes the overlay and does nothing else
    return;
  }
  t.dx = e.clientX - t.x;
  t.dy = e.clientY - t.y;
  if (Math.abs(t.dx) >= SWIPE_PX && Math.abs(t.dx) > Math.abs(t.dy)) {
    step(t.dx > 0 ? -1 : 1, true); // dragging right brings the previous one back
  } else if (Math.hypot(t.dx, t.dy) < MOVE_PX) {
    // The edge strips step; a tap in the middle leaves the screensaver.
    const edge = (innerWidth * state.zone) / 100;
    if (e.clientX < edge) step(-1, true);
    else if (e.clientX > innerWidth - edge) step(1, true);
    else leaveScreensaver(); // the middle: leave the screensaver
  }
});

addEventListener("keydown", (e) => {
  if (e.key === "ArrowLeft") step(-1, true);
  else if (e.key === "ArrowRight") step(1, true);
  else if (e.key === "i" || (e.key === "Escape" && !infoEl.hidden)) toggleInfo();
});

let resizeTimer;
addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => state.current && render(layers[state.active], state.current), 200);
});

// -- start ---------------------------------------------------------------------------------
async function main() {
  try {
    const { body } = await getJson("api/config");
    state.interval = body.interval ?? state.interval;
    state.pause = body.pause ?? state.pause;
    state.zone = body.zone ?? state.zone;
    state.showCaption = body.show_caption ?? true;
    state.profileNames = body.profiles || [];
  } catch (e) { /* defaults; the first request for the day reports real problems */ }

  // While the day's set is being prepared, ask often; afterwards only look for a new day.
  for (;;) {
    const complete = await loadDay();
    await sleep(complete ? POLL_MS : state.collages.length ? 15000 : 3000);
  }
}
main();
