// Collage layout: random guillotine partitions, keeping the one that crops the photos least.

function mulberry(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Split `items` (indices) into `rect` {x,y,w,h in 0..1 of the stage}, appending to `out`.
function partition(items, rect, ratios, aspect, rnd, out) {
  if (items.length === 1) {
    out[items[0]] = rect;
    return;
  }
  const k = 1 + Math.floor(rnd() * (items.length - 1));
  const first = items.slice(0, k);
  const rest = items.slice(k);
  const rectAspect = (rect.w * aspect) / rect.h; // on-screen width / height
  // Side by side if the area is wide, stacked if tall; sometimes the other way for variety.
  const sideBySide = rnd() < 0.15 ? rectAspect < 1 : rectAspect >= 1;
  const sum = (group, f) => group.reduce((s, i) => s + f(ratios[i]), 0);
  let share;
  if (sideBySide) {
    // Equal heights: widths proportional to the groups' summed aspect ratios.
    const a = sum(first, (r) => r), b = sum(rest, (r) => r);
    share = a / (a + b);
  } else {
    const a = sum(first, (r) => 1 / r), b = sum(rest, (r) => 1 / r);
    share = a / (a + b);
  }
  // The ratio-driven share alone can produce strips, so also try shares by photo count and
  // random ones; the scoring picks what fits.
  const pick = rnd();
  if (pick < 0.35) share = first.length / items.length;
  else if (pick < 0.65) share = 0.35 + rnd() * 0.3;
  share = Math.min(0.7, Math.max(0.3, share));
  if (sideBySide) {
    partition(first, { x: rect.x, y: rect.y, w: rect.w * share, h: rect.h }, ratios, aspect, rnd, out);
    partition(rest, { x: rect.x + rect.w * share, y: rect.y, w: rect.w * (1 - share), h: rect.h }, ratios, aspect, rnd, out);
  } else {
    partition(first, { x: rect.x, y: rect.y, w: rect.w, h: rect.h * share }, ratios, aspect, rnd, out);
    partition(rest, { x: rect.x, y: rect.y + rect.h * share, w: rect.w, h: rect.h * (1 - share) }, ratios, aspect, rnd, out);
  }
}

// No strips: a tile must be at least this large (fraction of the stage) and not extremely wide
// or tall on screen, or people in it can't be seen.
const MIN_W = 0.2, MIN_H = 0.25, MAX_TILE_ASPECT = 2.2, MIN_TILE_ASPECT = 0.45;

function score(rects, ratios, aspect) {
  let s = 0;
  rects.forEach((r, i) => {
    const tile = (r.w * aspect) / r.h;
    s += Math.abs(Math.log(tile / ratios[i]));
    if (r.w < MIN_W || r.h < MIN_H || tile > MAX_TILE_ASPECT || tile < MIN_TILE_ASPECT) s += 100;
  });
  return s;
}

// ratios: photo width/height. aspect: stage width/height. Returns one rect per photo.
export function bestLayout(ratios, aspect, seed = 1, trials = 600) {
  const rnd = mulberry(seed);
  let best = null, bestScore = Infinity;
  for (let t = 0; t < trials; t++) {
    const order = ratios.map((_, i) => i).sort(() => rnd() - 0.5);
    const rects = [];
    partition(order, { x: 0, y: 0, w: 1, h: 1 }, ratios, aspect, rnd, rects);
    const s = score(rects, ratios, aspect);
    if (s < bestScore) { best = rects; bestScore = s; }
  }
  return best;
}
