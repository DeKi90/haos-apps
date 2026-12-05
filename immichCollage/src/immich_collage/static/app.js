import { bestLayout } from "./layout.js";

const layers = [document.getElementById("a"), document.getElementById("b")];
const captionEl = document.getElementById("caption");
const messageEl = document.getElementById("message");
const infoEl = document.getElementById("info");
const pinned = new URLSearchParams(location.search).get("profile");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// All URLs are relative: behind Home Assistant's ingress the path prefix is dynamic.
async function getJson(url) {
  const r = await fetch(url);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.error || `HTTP ${r.status}`);
  return body;
}

function preload(url) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = img.onerror = () => resolve(img);
    img.src = url;
  });
}

async function fetchCollage() {
  const query = pinned ? `?profile=${encodeURIComponent(pinned)}` : "";
  const collage = await getJson(`api/next${query}`);
  await Promise.all(collage.photos.map((p) => preload(p.url)));
  collage.seed = Math.floor(Math.random() * 2 ** 31);
  return collage;
}

function render(layer, collage) {
  const aspect = innerWidth / innerHeight;
  const rects = bestLayout(collage.photos.map((p) => p.ratio), aspect, collage.seed);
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

let showCaption = true;
let profileNames = [];

// Tap the page (or press "i") to see the address to use in wallpanel. In Home Assistant the
// page's own path is the ingress path, /api/hassio_ingress/<token>/.
function buildInfo() {
  const path = location.pathname.endsWith("/") ? location.pathname : location.pathname + "/";
  const add = (tag, text) => {
    const el = document.createElement(tag);
    el.textContent = text;
    infoEl.append(el);
  };
  infoEl.replaceChildren();
  add("h2", "Immich Collage: address for wallpanel");
  add("h3", "Add this to your wallpanel configuration");
  add("code", `image_url: "iframe+${path}"`);
  if (!path.startsWith("/api/hassio_ingress/")) {
    add("p", "This page is not opened through Home Assistant, so this is its local address.");
  }
  if (profileNames.length > 1) {
    add("h3", "To show one profile only");
    for (const name of profileNames) add("code", `image_url: "iframe+${path}?profile=${encodeURIComponent(name)}"`);
  }
  add("p", "Tap anywhere to close.");
}

function toggleInfo() {
  if (infoEl.hidden) buildInfo();
  infoEl.hidden = !infoEl.hidden;
}
addEventListener("click", toggleInfo);
addEventListener("keydown", (e) => { if (e.key === "i" || (e.key === "Escape" && !infoEl.hidden)) toggleInfo(); });

let current = null;
let active = 0;

function show(collage) {
  const next = 1 - active;
  render(layers[next], collage);
  layers[next].classList.add("visible");
  layers[active].classList.remove("visible");
  active = next;
  current = collage;
  captionEl.textContent = showCaption ? caption(collage) : "";
  messageEl.textContent = "";
}

let resizeTimer;
addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => current && render(layers[active], current), 200);
});

async function main() {
  let interval = 30;
  try {
    const config = await getJson("api/config");
    interval = config.interval;
    showCaption = config.show_caption;
    profileNames = config.profiles || [];
  } catch (e) { /* defaults; the first collage request reports real problems */ }

  let pending = fetchCollage();
  for (;;) {
    let collage;
    try {
      collage = await pending;
    } catch (error) {
      if (!current) messageEl.textContent = error.message;
      await sleep(15000); // keep the last collage on screen and try again
      pending = fetchCollage();
      continue;
    }
    show(collage);
    pending = fetchCollage(); // fetched and preloaded while this one is on screen
    pending.catch(() => {});
    await sleep(interval * 1000);
  }
}
main();
