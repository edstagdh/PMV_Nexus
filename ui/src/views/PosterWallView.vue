<script setup>
// The poster wall (4.0.0): the library's videos as an endless wall of posters, repeating in every
// direction. The same filters, search and sort as the library (the same URL keys: open it from the
// library with your filters, or set them here). Drag, fling, scroll or use the arrow keys; the
// poster in the middle is picked and plays its preview; Enter (or a double-click) opens it --
// its page or full screen (My Settings → Poster wall).
import { t, formatNumber } from "../lib/i18n.js";
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from "vue";
import { useRoute, useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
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
    schedule();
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
const GAP = 14;
const stage = ref(null);
const view = ref({ w: 1200, h: 800 });
const tileW = computed(() => session.prefs.postersSize);
const pictureH = computed(() => Math.round(tileW.value * ({ poster: 1.5, wide: 0.5625, square: 1 }[session.prefs.postersShape] || 0.5625)));
const tileH = computed(() => pictureH.value + (session.prefs.postersTitles ? 30 : 0));
const cellW = computed(() => tileW.value + GAP);
const cellH = computed(() => tileH.value + GAP);
const offset = { x: 0, y: 0 };          // world position of the view's centre
const velocity = { x: 0, y: 0 };
let target = null;                      // {x, y}: easing towards (arrow keys, clicks)
const tiles = ref([]);
const picked = ref(null);               // {i, j, item}

const stride = computed(() => { const n = items.value.length; return n <= 2 ? 1 : Math.max(1, Math.round(n * 0.381966)); });
const mod = (a, n) => ((a % n) + n) % n;
const itemAt = (i, j) => items.value[mod(i + j * stride.value, items.value.length)];

function layout() {
  const n = items.value.length;
  if (!n) { tiles.value = []; picked.value = null; return; }
  const { w, h } = view.value;
  const cw = cellW.value, ch = cellH.value;
  const left = offset.x - w / 2, top = offset.y - h / 2;
  const i0 = Math.floor(left / cw) - 1, i1 = Math.ceil((left + w) / cw) + 1;
  const j0 = Math.floor(top / ch) - 1, j1 = Math.ceil((top + h) / ch) + 1;
  const ci = Math.round(offset.x / cw), cj = Math.round(offset.y / ch);
  const out = [];
  for (let j = j0; j <= j1; j++) {
    for (let i = i0; i <= i1; i++) {
      out.push({ key: `${i}:${j}`, i, j, x: i * cw - left - tileW.value / 2, y: j * ch - top - tileH.value / 2,
                 item: itemAt(i, j), picked: i === ci && j === cj });
    }
  }
  tiles.value = out;
  const pickedNow = out.find((tl) => tl.picked);
  if (pickedNow && (picked.value?.i !== pickedNow.i || picked.value?.j !== pickedNow.j)) {
    picked.value = { i: pickedNow.i, j: pickedNow.j, item: pickedNow.item };
    queuePreview();
  }
}

// ---- motion ----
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
  } else if (!dragging && (Math.abs(velocity.x) > 5 || Math.abs(velocity.y) > 5)) {
    offset.x += velocity.x * dt;
    offset.y += velocity.y * dt;
    const decay = Math.exp(-dt * 3.5);
    velocity.x *= decay; velocity.y *= decay;
    moving = true;
    if (Math.abs(velocity.x) <= 5 && Math.abs(velocity.y) <= 5) snap();
  }
  layout();
  if (moving) schedule();
}
function snap() {
  target = { x: Math.round(offset.x / cellW.value) * cellW.value, y: Math.round(offset.y / cellH.value) * cellH.value };
  velocity.x = velocity.y = 0;
  schedule();
}
function moveBy(di, dj) {
  const base = target || { x: Math.round(offset.x / cellW.value) * cellW.value, y: Math.round(offset.y / cellH.value) * cellH.value };
  target = { x: base.x + di * cellW.value, y: base.y + dj * cellH.value };
  velocity.x = velocity.y = 0;
  schedule();
}

// drag / fling
let dragging = false;
let lastPt = null;
let moved = 0;
function down(e) {
  if (e.button !== undefined && e.button !== 0) return;
  dragging = true; moved = 0; target = null;
  lastPt = { x: e.clientX, y: e.clientY, t: performance.now() };
  velocity.x = velocity.y = 0;
  stage.value?.setPointerCapture?.(e.pointerId);
}
function move(e) {
  wake();
  if (!dragging) return;
  const now = performance.now();
  const dx = e.clientX - lastPt.x, dy = e.clientY - lastPt.y;
  moved += Math.abs(dx) + Math.abs(dy);
  offset.x -= dx; offset.y -= dy;
  const dt = Math.max(1, now - lastPt.t) / 1000;
  velocity.x = 0.7 * velocity.x + 0.3 * (-dx / dt);
  velocity.y = 0.7 * velocity.y + 0.3 * (-dy / dt);
  lastPt = { x: e.clientX, y: e.clientY, t: now };
  schedule();
}
function up() {
  if (!dragging) return;
  dragging = false;
  if (performance.now() - (lastPt?.t || 0) > 80) { velocity.x = velocity.y = 0; snap(); }
  else schedule();
}
function wheel(e) {
  e.preventDefault();
  wake();
  const k = session.prefs.postersSpeed / 3;
  const dx = (e.shiftKey ? e.deltaY : e.deltaX) * k, dy = (e.shiftKey ? 0 : e.deltaY) * k;
  target = null;
  offset.x += dx; offset.y += dy;
  clearTimeout(wheelSnap);
  wheelSnap = setTimeout(snap, 180);
  schedule();
}
let wheelSnap = null;
function clickTile(tl) {
  if (moved > 6) return;
  if (tl.picked) return;
  target = { x: tl.i * cellW.value, y: tl.j * cellH.value };
  schedule();
}

// ---- preview of the picked poster ----
const previewing = ref("");
let previewTimer = null;
function queuePreview() {
  clearTimeout(previewTimer);
  previewing.value = "";
  if (!session.prefs.postersPreview || !picked.value?.item?.preview_path) return;
  previewTimer = setTimeout(() => { previewing.value = picked.value.item.id; }, session.prefs.postersPreviewDelay);
}

// ---- opening ----
const playing = ref(null);
const playerEl = ref(null);
function openItem(item) {
  if (!item) return;
  if (session.prefs.postersEnter === "play" && hasPermission("library.stream")) {
    playing.value = item;
    nextTick(() => { playerEl.value?.requestFullscreen?.().catch(() => {}); playerEl.value?.play?.().catch(() => {}); });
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
function wake() {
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
  else if (e.key === "Home") { target = { x: 0, y: 0 }; schedule(); }
}
function toggleFilters() { showFilters.value = !showFilters.value; if (showFilters.value) loadFacets(); wake(); }

let ro = null;
onMounted(() => {
  ro = new ResizeObserver(([entry]) => { view.value = { w: entry.contentRect.width, h: entry.contentRect.height }; schedule(); });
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
  clearTimeout(previewTimer); clearTimeout(idleTimer); clearTimeout(wheelSnap); clearTimeout(searchTimer);
  controller?.abort();
});
watch([tileW, tileH], () => { snap(); });

const posterOf = (it) => thumbUrl(it);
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

    <div ref="stage" class="pw-stage" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up" @wheel="wheel">
      <div v-for="tl in tiles" :key="tl.key" class="tile" :class="{ picked: tl.picked }"
           :style="{ transform: `translate3d(${tl.x}px, ${tl.y}px, 0)`, width: `${tileW}px` }"
           @click="clickTile(tl)" @dblclick="openItem(tl.item)">
        <div class="pic" :style="{ height: `${pictureH}px` }">
          <img v-if="posterOf(tl.item)" :src="posterOf(tl.item)" alt="" draggable="false" loading="lazy">
          <div v-else class="noimg"><Icon name="image" /></div>
          <video v-if="tl.picked && previewing === tl.item.id" :src="previewUrl(tl.item)" autoplay muted loop playsinline />
          <span v-if="tl.item.tech_duration" class="dur">{{ formatDuration(parseDurationSeconds(tl.item.tech_duration)) }}</span>
        </div>
        <div v-if="session.prefs.postersTitles" class="ttl" :title="tl.item.title" dir="auto">{{ tl.item.title }}</div>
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
      <span class="keys muted">{{ $t("Arrows move · Enter opens · F filters · Esc closes") }}</span>
    </footer>

    <div v-if="playing" class="pw-player" @click.self="closePlayer">
      <video ref="playerEl" :src="streamUrl(playing)" controls autoplay playsinline />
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
.pw-stage { position: absolute; inset: 0; touch-action: none; user-select: none; }
.tile { position: absolute; left: 0; top: 0; will-change: transform; transition: filter 0.25s; filter: brightness(0.62) saturate(0.85); cursor: pointer; }
.tile.picked { filter: none; z-index: 2; }
.pic { position: relative; border-radius: 0.6rem; overflow: hidden; background: #15171c; box-shadow: 0 0.6rem 1.6rem -0.6rem rgba(0, 0, 0, 0.8); transition: transform 0.25s, box-shadow 0.25s; }
.tile.picked .pic { transform: scale(1.08); box-shadow: 0 0 0 2px var(--accent), 0 1.2rem 3rem -0.8rem color-mix(in srgb, var(--accent) 60%, transparent); }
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
.pw-player video { width: 100%; height: 100%; }
.pw-player .close { position: absolute; top: 1rem; inset-inline-end: 1rem; color: #fff; }
@media (max-width: 40rem) { .pw-search { width: 8rem; } .pw-foot .keys { display: none; } .pw-bar h1 { display: none; } }
@media (prefers-reduced-motion: reduce) { .tile, .pic { transition: none; } }
</style>
