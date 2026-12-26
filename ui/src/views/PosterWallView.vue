<script setup>
// The poster wall (4.0.0): the library's videos as an endless wall of posters, repeating in every
// direction. The same filters, search and sort as the library (the same URL keys: open it from the
// library with your filters, or set them here). 4.1.0: drag, fling or scroll and it glides freely
// until it stops; the poster under the mouse plays its preview and a click opens it -- its page or
// full screen (My Settings → Mosaic view). The arrow keys (keyboards, TV remotes) move one poster
// at a time and pick the one in the middle; Enter opens that one.
import { t, formatNumber } from "../lib/i18n.js";
import { ref, shallowRef, computed, watch, onMounted, onBeforeUnmount, nextTick } from "vue";
import { useRoute, useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
import VideoPlayer from "../components/VideoPlayer.vue";
import FilterPanel from "../components/FilterPanel.vue";
import { api, qs } from "../lib/api.js";
import { session, savePref, hasPermission } from "../stores/session.js";
import { live } from "../stores/live.js";
import { libraryState, filterCount, toApiParams, newSeed } from "../lib/libraryQuery.js";
import { thumbUrl, previewUrl, formatDuration, parseDurationSeconds } from "../lib/format.js";
import { lastLibraryLocation } from "../lib/nav.js";

const route = useRoute();
const router = useRouter();
const visitSeed = newSeed();
const state = computed(() => libraryState(route.query, session.prefs, visitSeed));
const items = ref([]);
const total = ref(0);
const loading = ref(true);
const error = ref("");
const showFilters = ref(false);
const facets = ref(null);
const searchText = ref(state.value.q);

// ---- data ----
let controller = null;
async function load() {
  controller?.abort();
  const mine = (controller = new AbortController());
  loading.value = true;
  try {
    const r = await api(`/api/library/posters?${qs({ ...toApiParams(state.value), limit: session.prefs.postersMax,
      shuffle: session.prefs.postersOrder === "shuffle" || undefined })}`, { signal: mine.signal });
    items.value = r.items;
    total.value = r.total;
    error.value = "";
    offset.x = 0; offset.y = 0; velocity.x = 0; velocity.y = 0; target = null;
    layout(true);
  } catch (err) { if (err.name !== "AbortError") error.value = err.message || t("Could not load the videos"); }
  finally { if (mine === controller) loading.value = false; }
}
watch(() => JSON.stringify(toApiParams(state.value)), load);
watch(() => [session.prefs.postersMax, session.prefs.postersOrder], load);
async function loadFacets() {
  if (facets.value) return;
  try { facets.value = live.summary?.facets || (await api("/api/library/summary")).facets; } catch { /* filters fill in later */ }
}

function setQuery(patch) {
  const next = { ...route.query, ...patch };
  delete next.page;
  for (const [k, v] of Object.entries(next)) if (v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length)) delete next[k];
  router.replace({ name: "posters", query: next });
}
function clearFilters() {
  const { sort, dir, seed } = route.query;
  router.replace({ name: "posters", query: { ...(sort ? { sort } : {}), ...(dir ? { dir } : {}), ...(seed ? { seed } : {}) } });
  searchText.value = "";
}
let searchTimer = null;
watch(searchText, (v) => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { if (v !== state.value.q) setQuery({ q: v }); }, 300); });

// ---- geometry ----
// 4.1.0 (smooth): the tiles sit at fixed places in one layer and only that layer moves (its
// transform, set straight from the animation frame, outside Vue). Vue renders the tiles again
// only when a row or column comes into view or leaves -- not on every frame. No filters, no
// shadows and no will-change on the tiles: those made every tile a separate GPU layer.
const GAP = 14;
const stage = ref(null);
const layer = ref(null);
const view = ref({ w: 1200, h: 800 });
const tileW = computed(() => session.prefs.postersSize);
const pictureH = computed(() => Math.round(tileW.value * ({ poster: 1.5, wide: 0.5625, square: 1 }[session.prefs.postersShape] || 0.5625)));
const tileH = computed(() => pictureH.value + (session.prefs.postersTitles ? 30 : 0));
const cellW = computed(() => tileW.value + GAP);
const cellH = computed(() => tileH.value + GAP);
const offset = { x: 0, y: 0 };          // world position of the view's centre
const velocity = { x: 0, y: 0 };
let target = null;                      // {x, y}: easing towards (arrow keys, Home)
const tiles = shallowRef([]);   // 4.5.0: plain objects (no deep reactivity for hundreds of tiles)
let range = null;                       // the cells rendered: {i0, i1, j0, j1} (the screen plus a margin)
// The picked tile: the one under the mouse; with the keyboard (or a TV remote) the one in the middle.
const picked = ref(null);               // {key, i, j, item}
let keys = false;                       // moving with the keyboard: the middle tile is picked
let pointer = null;                     // {x, y} inside the stage, while the mouse is over it

const stride = computed(() => { const n = items.value.length; return n <= 2 ? 1 : Math.max(1, Math.round(n * 0.381966)); });
const mod = (a, n) => ((a % n) + n) % n;
const itemAt = (i, j) => items.value[mod(i + j * stride.value, items.value.length)];

function place() {
  const el = layer.value;
  if (el) el.style.transform = `translate3d(${Math.round(view.value.w / 2 - offset.x)}px, ${Math.round(view.value.h / 2 - offset.y)}px, 0)`;
}
// 4.5.0 (smoother): the tiles are rendered for the screen plus a margin of MARGIN cell(s), and again
// only when the screen reaches the edge of that -- not each time a row or column comes into view --
// so pictures load before they show; tiles kept from one render to the next are the same objects.
const MARGIN = 1;
function layout(force = false) {
  const n = items.value.length;
  if (!n) { tiles.value = []; range = null; setPicked(null); return; }
  const { w, h } = view.value;
  const cw = cellW.value, ch = cellH.value;
  const left = offset.x - w / 2, top = offset.y - h / 2;
  const i0 = Math.floor(left / cw), i1 = Math.ceil((left + w) / cw);
  const j0 = Math.floor(top / ch), j1 = Math.ceil((top + h) / ch);
  const r = range;
  if (force || !r || i0 < r.i0 || i1 > r.i1 || j0 < r.j0 || j1 > r.j1) {
    const m = MARGIN;
    range = { i0: i0 - m, i1: i1 + m, j0: j0 - m, j1: j1 + m };
    const old = force ? new Map() : new Map(tiles.value.map((tl) => [tl.key, tl]));
    const out = [];
    for (let j = range.j0; j <= range.j1; j++) {
      for (let i = range.i0; i <= range.i1; i++) {
        const key = `${i}:${j}`;
        out.push(old.get(key) || { key, i, j, x: i * cw - tileW.value / 2, y: j * ch - tileH.value / 2, item: itemAt(i, j) });
      }
    }
    tiles.value = out;
  }
  place();
  // the picked tile follows the mouse, but not while the wall moves under it: that would draw
  // every tile again each time one passes under the mouse (picked again once it stops)
  if (keys || !(dragging || Math.abs(velocity.x) > 4 || Math.abs(velocity.y) > 4)) pick();
  else if (picked.value) setPicked(null);
}
// the cell at a point of the stage (null in the gap between tiles)
function cellAt(px, py) {
  const wx = offset.x + px - view.value.w / 2, wy = offset.y + py - view.value.h / 2;
  const i = Math.round(wx / cellW.value), j = Math.round(wy / cellH.value);
  if (Math.abs(wx - i * cellW.value) > tileW.value / 2 || Math.abs(wy - j * cellH.value) > tileH.value / 2) return null;
  return { i, j };
}
function pick() {
  const c = keys ? { i: Math.round(offset.x / cellW.value), j: Math.round(offset.y / cellH.value) }
    : pointer ? cellAt(pointer.x, pointer.y) : null;
  setPicked(c && { key: `${c.i}:${c.j}`, i: c.i, j: c.j, item: itemAt(c.i, c.j) });
}
function setPicked(next) {
  if ((next?.key || null) === (picked.value?.key || null) && next?.item === picked.value?.item) return;
  picked.value = next;
  queuePreview();
}

// ---- motion: free, gliding until it stops (no snapping to a tile) ----
const FRICTION = 3;                     // per second: the glide slows by e^-3 a second
const MAX_SPEED = 9000;                 // px / s
let raf = 0;
let last = 0;
function schedule() { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } }
function frame(now) {
  raf = 0;
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  let moving = false;
  if (target) {
    const k = 1 - Math.exp(-dt * 12);
    offset.x += (target.x - offset.x) * k;
    offset.y += (target.y - offset.y) * k;
    if (Math.hypot(target.x - offset.x, target.y - offset.y) < 0.5) { offset.x = target.x; offset.y = target.y; target = null; }
    else moving = true;
  } else if (!dragging && (Math.abs(velocity.x) > 4 || Math.abs(velocity.y) > 4)) {
    offset.x += velocity.x * dt;
    offset.y += velocity.y * dt;
    const decay = Math.exp(-dt * FRICTION);
    velocity.x *= decay; velocity.y *= decay;
    moving = true;
  } else if (!dragging) { velocity.x = velocity.y = 0; }   // dragging: keep the speed for the fling
  layout();
  if (moving) schedule();
}
const cap = (v) => Math.max(-MAX_SPEED, Math.min(MAX_SPEED, v));
function stopGlide() { velocity.x = velocity.y = 0; target = null; }
function moveBy(di, dj) {
  keys = true;
  const base = target || { x: Math.round(offset.x / cellW.value) * cellW.value, y: Math.round(offset.y / cellH.value) * cellH.value };
  target = { x: base.x + di * cellW.value, y: base.y + dj * cellH.value };
  velocity.x = velocity.y = 0;
  schedule();
}

// drag / fling (mouse, touch, pen); a press that doesn't move is a click
let dragging = false;
let lastPt = null;
let moved = 0;
let downAt = null;
function stagePoint(e) {
  const r = stage.value.getBoundingClientRect();
  return { x: e.clientX - r.left, y: e.clientY - r.top };
}
function down(e) {
  if (e.button !== undefined && e.button !== 0) return;
  dragging = true; moved = 0; stopGlide();
  lastPt = { x: e.clientX, y: e.clientY, t: performance.now() };
  downAt = stagePoint(e);
  if (e.pointerType !== "mouse") { keys = false; pointer = null; }   // a finger doesn't hover
  stage.value?.setPointerCapture?.(e.pointerId);
}
function cancel() { if (dragging) { dragging = false; schedule(); } }
function move(e) {
  wake();
  if (e.pointerType === "mouse") { keys = false; pointer = stagePoint(e); }
  if (!dragging) { if (e.pointerType === "mouse") pick(); return; }
  const now = performance.now();
  const dx = e.clientX - lastPt.x, dy = e.clientY - lastPt.y;
  moved += Math.abs(dx) + Math.abs(dy);
  offset.x -= dx; offset.y -= dy;
  const dt = Math.max(1, now - lastPt.t) / 1000;
  velocity.x = cap(0.6 * velocity.x + 0.4 * (-dx / dt));
  velocity.y = cap(0.6 * velocity.y + 0.4 * (-dy / dt));
  lastPt = { x: e.clientX, y: e.clientY, t: now };
  schedule();
}
function up(e) {
  if (!dragging) return;
  dragging = false;
  if (moved <= 6) {                   // a click / tap, not a drag
    velocity.x = velocity.y = 0;
    const c = downAt && cellAt(downAt.x, downAt.y);
    if (!c) return;
    const item = itemAt(c.i, c.j);
    // A mouse click opens it; a tap on a touch screen picks it first (its preview), the next opens.
    if (e.pointerType === "mouse" || picked.value?.key === `${c.i}:${c.j}`) openItem(item);
    else { keys = false; pointer = downAt; pick(); }
    return;
  }
  if (performance.now() - (lastPt?.t || 0) > 80) velocity.x = velocity.y = 0; // held still before letting go
  schedule();
}
function leave(e) { if (e.pointerType === "mouse" && !dragging) { pointer = null; if (!keys) pick(); } }
// The wheel: a mouse wheel's notches push the mosaic, which glides on and slows down; a touchpad
// (small, frequent steps that already glide by themselves) moves it directly.
function wheel(e) {
  e.preventDefault();
  wake();
  target = null;
  const k = session.prefs.postersSpeed / 3;
  const unit = e.deltaMode === 1 ? 40 : e.deltaMode === 2 ? view.value.h : 1;
  let dx = (e.shiftKey ? e.deltaY : e.deltaX) * unit * k, dy = (e.shiftKey ? 0 : e.deltaY) * unit * k;
  const notch = e.deltaMode !== 0 || Math.max(Math.abs(e.deltaX), Math.abs(e.deltaY)) >= 50;
  if (notch) {
    velocity.x = cap(velocity.x + dx * FRICTION);   // glides about dx far
    velocity.y = cap(velocity.y + dy * FRICTION);
  } else {
    velocity.x = velocity.y = 0;
    offset.x += dx; offset.y += dy;
  }
  schedule();
}

// ---- preview: only the picked tile's (under the mouse; the middle one with the keyboard) ----
const previewing = ref("");
let previewTimer = null;
function queuePreview() {
  clearTimeout(previewTimer);
  previewing.value = "";
  const it = picked.value?.item;
  if (!session.prefs.postersPreview || !it?.preview_path) return;
  const key = picked.value.key;
  const start = () => {
    if (picked.value?.key !== key) return;
    // not while it glides past: wait until it has (almost) stopped
    if (Math.hypot(velocity.x, velocity.y) > 60 || target) { previewTimer = setTimeout(start, 120); return; }
    previewing.value = key;
  };
  previewTimer = setTimeout(start, Math.max(120, session.prefs.postersPreviewDelay));
}

// ---- opening ----
const playing = ref(null);
const playerEl = ref(null);
function openItem(item) {
  if (!item) return;
  if (session.prefs.postersEnter === "play" && hasPermission("library.stream")) {
    playing.value = item;
    // 4.1.0: the library's player (its volume, controls, 720p, watched time), full screen with its close button
    nextTick(() => { playerEl.value?.requestFullscreen?.().catch(() => {}); });
  } else {
    router.push({ name: "video", params: { id: item.id } });
  }
}
function closePlayer() {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  playing.value = null;
}
function onFullscreen() { if (!document.fullscreenElement && playing.value) playing.value = null; }
function close() {
  router.push(lastLibraryLocation?.() || { name: "library" });
}

// ---- keys, idle ----
const idle = ref(false);
let idleTimer = null;
let woke = 0;
function wake() {
  const now = performance.now();
  if (!idle.value && now - woke < 250) return;   // called on every mouse move: at most 4 times a second
  woke = now;
  idle.value = false;
  clearTimeout(idleTimer);
  const s = session.prefs.postersHideUi;
  if (s) idleTimer = setTimeout(() => { if (!showFilters.value) idle.value = true; }, s * 1000);
}
function key(e) {
  if (e.target.closest?.("input, select, textarea") || playing.value) {
    if (e.key === "Escape" && playing.value) closePlayer();
    return;
  }
  wake();
  const step = e.shiftKey ? 3 : 1;
  const map = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
  if (map[e.key]) { e.preventDefault(); moveBy(...map[e.key]); return; }
  if (e.key === "Enter") { e.preventDefault(); openItem(picked.value?.item); return; }
  if (e.key === "Escape") { if (showFilters.value) showFilters.value = false; else close(); return; }
  if (e.key === "+" || e.key === "=") savePref("postersSize", Math.min(480, session.prefs.postersSize + 20));
  else if (e.key === "-") savePref("postersSize", Math.max(120, session.prefs.postersSize - 20));
  else if (e.key.toLowerCase() === "f") toggleFilters();
  else if (e.key === "Home") { keys = true; target = { x: 0, y: 0 }; schedule(); }
}
function toggleFilters() { showFilters.value = !showFilters.value; if (showFilters.value) loadFacets(); wake(); }

let ro = null;
onMounted(() => {
  ro = new ResizeObserver(([entry]) => { view.value = { w: entry.contentRect.width, h: entry.contentRect.height }; layout(true); });
  if (stage.value) ro.observe(stage.value);
  window.addEventListener("keydown", key);
  document.addEventListener("fullscreenchange", onFullscreen);
  load();
  wake();
});
onBeforeUnmount(() => {
  ro?.disconnect();
  window.removeEventListener("keydown", key);
  document.removeEventListener("fullscreenchange", onFullscreen);
  cancelAnimationFrame(raf);
  clearTimeout(previewTimer); clearTimeout(idleTimer); clearTimeout(searchTimer);
  controller?.abort();
});
// a new size or shape: the same spot stays in the middle
watch([cellW, cellH], ([cw, ch], [ow, oh]) => { offset.x *= cw / ow; offset.y *= ch / oh; stopGlide(); layout(true); });
watch(() => items.value, () => layout(true));

// 4.5.0: a small copy of the thumbnail, just big enough for the poster (the server makes and keeps it)
const SMALL = [160, 240, 320, 480, 640];
const posterWidth = computed(() => SMALL.find((w) => w >= tileW.value * (window.devicePixelRatio || 1)) || 0);
const posterOf = (it) => { const u = thumbUrl(it); return u && posterWidth.value ? `${u}&w=${posterWidth.value}` : u; };
const streamUrl = (it) => `/api/library/${encodeURIComponent(it.id)}/stream`;
const activeCount = computed(() => filterCount(state.value));
const repeats = computed(() => items.value.length && items.value.length < total.value);
</script>

<template>
  <div class="pw" :class="{ idle }" @pointermove="wake">
    <header class="pw-bar" :class="{ hide: idle }">
      <button class="btn btn-ghost btn-icon" :title="$t('Back to the library')" :aria-label="$t('Back to the library')" @click="close"><Icon name="back" /></button>
      <h1>{{ $t("Mosaic view") }}</h1>
      <span class="count muted">
        <template v-if="!loading || items.length">{{ $tn("{n} video", "{n} videos", total, { n: formatNumber(total) }) }}</template>
        <template v-if="repeats"> · {{ $t("the first {n} shown", { n: formatNumber(items.length) }) }}</template>
      </span>
      <span style="flex: 1" />
      <input v-model="searchText" class="input pw-search" type="search" :placeholder="$t('Search…')" :aria-label="$t('Search')">
      <button class="btn btn-sm" :class="{ 'btn-primary': activeCount }" @click="toggleFilters">
        <Icon name="filter" :size="16" />{{ $t("Filters") }}<span v-if="activeCount" class="pill pill-accent">{{ activeCount }}</span></button>
      <button v-if="activeCount" class="btn btn-ghost btn-sm" @click="clearFilters">{{ $t("Clear") }}</button>
      <button class="btn btn-ghost btn-icon" :title="$t('Smaller posters')" :aria-label="$t('Smaller posters')"
              @click="savePref('postersSize', Math.max(120, session.prefs.postersSize - 20))">−</button>
      <button class="btn btn-ghost btn-icon" :title="$t('Bigger posters')" :aria-label="$t('Bigger posters')"
              @click="savePref('postersSize', Math.min(480, session.prefs.postersSize + 20))">+</button>
      <button class="btn btn-ghost btn-icon" :class="{ on: session.prefs.postersOrder === 'shuffle' }" :title="$t('Shuffle')" :aria-label="$t('Shuffle')"
              @click="session.prefs.postersOrder === 'shuffle' ? load() : savePref('postersOrder', 'shuffle')"><Icon name="shuffle" /></button>
    </header>
    <div v-if="showFilters" class="pw-filters">
      <FilterPanel :state="state" :facets="facets" :gone-count="live.summary?.gone_count" :active-count="activeCount"
                   @set="setQuery($event)" @clear="clearFilters" />
    </div>

    <div ref="stage" class="pw-stage" :class="{ hovering: picked && !idle }" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="cancel"
         @pointerleave="leave" @wheel="wheel">
      <div ref="layer" class="pw-layer" :style="{ '--tw': `${tileW}px`, '--ph': `${pictureH}px` }">
        <!-- 4.5.0: v-memo -- a tile already on screen isn't rendered again when others come and go -->
        <div v-for="tl in tiles" :key="tl.key" v-memo="[tl, picked?.key === tl.key, previewing === tl.key, session.prefs.postersTitles, posterWidth]"
             class="tile" :class="{ picked: picked?.key === tl.key }"
             :style="{ transform: `translate(${tl.x}px, ${tl.y}px)` }">
          <div class="pic">
            <img v-if="posterOf(tl.item)" :src="posterOf(tl.item)" alt="" draggable="false" decoding="async">
            <div v-else class="noimg"><Icon name="image" /></div>
            <video v-if="previewing === tl.key" :src="previewUrl(tl.item)" autoplay muted loop playsinline />
            <span v-if="tl.item.tech_duration" class="dur">{{ formatDuration(parseDurationSeconds(tl.item.tech_duration)) }}</span>
          </div>
          <div v-if="session.prefs.postersTitles" class="ttl" :title="tl.item.title" dir="auto">{{ tl.item.title }}</div>
        </div>
      </div>
      <div v-if="!loading && !items.length && !error" class="pw-empty card">
        <p>{{ $t("No videos match these filters.") }}</p>
        <button v-if="activeCount || state.q" class="btn btn-sm" @click="clearFilters">{{ $t("Clear all filters") }}</button>
      </div>
      <p v-if="error" class="pw-empty error-text">{{ error }}</p>
      <div v-if="loading && !items.length" class="pw-empty muted">{{ $t("Loading…") }}</div>
    </div>

    <footer v-if="picked && items.length" class="pw-foot" :class="{ hide: idle }">
      <strong dir="auto">{{ picked.item.title }}</strong>
      <span v-if="picked.item.creator" class="muted" dir="auto">{{ picked.item.creator }}</span>
      <span class="keys muted">{{ $t("Click or Enter opens · Arrows move · F filters · Esc closes") }}</span>
    </footer>

    <div v-if="playing" ref="playerEl" class="pw-player" @click.self="closePlayer">
      <VideoPlayer :src="streamUrl(playing)" :item-id="playing.id" :title="playing.title" :duration="parseDurationSeconds(playing.tech_duration) || undefined"
                   autoplay global-keys />
      <button class="btn btn-ghost btn-icon close" :aria-label="$t('Close')" @click="closePlayer"><Icon name="x" /></button>
    </div>
  </div>
</template>

<style scoped>
.pw { position: fixed; inset: 0; z-index: 90; background: radial-gradient(1400px 700px at 50% 120%, color-mix(in srgb, var(--accent) 10%, transparent), transparent 60%), #07080b; color: #f4f4f5; overflow: hidden; }
.pw.idle { cursor: none; }
.pw-bar { position: absolute; top: 0; inset-inline: 0; z-index: 3; display: flex; align-items: center; gap: 0.5rem; padding: 0.6rem 1rem;
  background: linear-gradient(to bottom, rgba(7, 8, 11, 0.92), rgba(7, 8, 11, 0)); transition: opacity 0.4s, transform 0.4s; }
.pw-bar h1 { margin: 0; font-size: 1.1rem; }
.pw-bar .count { font-size: 0.85rem; }
.pw-bar .on { color: var(--accent); }
.pw-search { width: 14rem; }
.hide { opacity: 0; pointer-events: none; transform: translateY(-0.5rem); }
.pw-filters { position: absolute; top: 3.5rem; inset-inline-end: 1rem; z-index: 4; width: min(40rem, calc(100vw - 2rem)); max-height: 75vh; overflow: auto;
  background: var(--panel); color: var(--text); border: 1px solid var(--border); border-radius: var(--radius-lg); box-shadow: var(--shadow); }
.pw-stage { position: absolute; inset: 0; touch-action: none; user-select: none; overflow: hidden; contain: strict; }
.pw-stage.hovering { cursor: pointer; }
/* one moving layer; the tiles inside it never move (see place()) */
.pw-layer { position: absolute; left: 0; top: 0; will-change: transform; }
.tile { position: absolute; left: 0; top: 0; width: var(--tw); contain: layout style; }
.tile.picked { z-index: 2; }
.pic { position: relative; height: var(--ph); border-radius: 0.6rem; overflow: hidden; background: #15171c; transition: transform 0.2s; }
/* the others are dimmed by a plain dark layer (cheap), not a filter on every tile */
.pic::after { content: ""; position: absolute; inset: 0; background: rgb(7 8 11 / 0.35); pointer-events: none; transition: opacity 0.2s; }
.tile.picked .pic::after { opacity: 0; }
.tile.picked .pic { transform: scale(1.06); box-shadow: 0 0 0 2px var(--accent), 0 1rem 2.4rem -0.8rem color-mix(in srgb, var(--accent) 55%, transparent); }
.pic img, .pic video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; pointer-events: none; }
.noimg { position: absolute; inset: 0; display: grid; place-items: center; color: #52525b; }
.dur { position: absolute; bottom: 0.35rem; inset-inline-end: 0.35rem; background: rgba(0, 0, 0, 0.75); font-size: 0.7rem; padding: 0.05rem 0.3rem; border-radius: 0.25rem; }
.ttl { margin-top: 0.45rem; font-size: 0.8rem; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: #d4d4d8; }
.tile.picked .ttl { color: #fff; font-weight: 600; }
.pw-foot { position: absolute; bottom: 0; inset-inline: 0; z-index: 3; display: flex; align-items: baseline; gap: 0.75rem; padding: 1.2rem 1.25rem 0.9rem;
  background: linear-gradient(to top, rgba(7, 8, 11, 0.95), rgba(7, 8, 11, 0)); transition: opacity 0.4s; }
.pw-foot strong { font-size: 1.05rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 50vw; }
.pw-foot .keys { margin-inline-start: auto; font-size: 0.8rem; }
.pw-empty { position: absolute; top: 45%; left: 50%; transform: translate(-50%, -50%); text-align: center; padding: 1.25rem 1.5rem; display: grid; gap: 0.75rem; justify-items: center; }
.pw-player { position: absolute; inset: 0; z-index: 6; background: #000; display: grid; place-items: center; }
.pw-player > :deep(.player) { width: 100%; height: 100%; border-radius: 0; }
.pw-player :deep(.skin) { aspect-ratio: auto; height: 100%; max-height: none; --media-border-radius: 0; }
.pw-player .close { position: absolute; top: 1rem; inset-inline-end: 1rem; color: #fff; }
@media (max-width: 40rem) { .pw-search { width: 8rem; } .pw-foot .keys { display: none; } .pw-bar h1 { display: none; } }
@media (prefers-reduced-motion: reduce) { .tile, .pic { transition: none; } }
</style>
