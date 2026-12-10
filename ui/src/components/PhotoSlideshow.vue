<script setup>
// A performer's photos, one at a time, cross-fading to the next every few
// seconds (paused while the pointer is over it or the tab is hidden). Shows
// each photo whole (portrait ThePornDB photos aren't cropped). With more than
// one photo (2.17.2): arrows on the sides, drag / swipe sideways, the
// keyboard's ←/→ when focused, and the dots jump to a photo.
// 3.14.0: while dragging, the next (or previous) photo comes in beside it and
// a swipe slides it in; bigger dots (always one row) and arrows; a small badge
// says which site a photo came from (`sources`: tpdb | fansdb | stashdb | own),
// with the site's own icon (GET /api/performers/site-icon/<site>) or its name.
// 3.14.1: the page reloads the profile whenever any performer changes (the photo check, Faces):
// the photo you're on stays (same address, else the same place) instead of going back to the
// first; and once you move by hand, it stops moving on its own (until you leave the page).
import { ref, computed, watch, onMounted, onBeforeUnmount } from "vue";
import Icon from "./Icon.vue";
import PerformerPlaceholder from "./PerformerPlaceholder.vue";

const props = defineProps({ photos: { type: Array, default: () => [] }, alt: String, interval: { type: Number, default: 5000 },
  gender: { type: String, default: "unknown" }, // placeholder without photos (2.17.0)
  sources: { type: Array, default: () => [] } });
const SITE_NAMES = { tpdb: "ThePornDB", fansdb: "FansDB", stashdb: "StashDB", pmvstash: "PMVStash", babepedia: "Babepedia" };   // 3.15.0: Babepedia; i18n-ignore: site names
const index = ref(0);
const loaded = ref(new Set([0]));
const box = ref(null);
let timer = null;
let paused = false;
let byHand = false;   // moved by hand: no more moving on its own
const count = computed(() => props.photos.length);
const wrap = (n) => (n + count.value) % count.value;

function show(n) {
  if (!count.value) return;
  index.value = wrap(n);
  // Preload the neighbours, so moving either way is instant.
  loaded.value = new Set([...loaded.value, index.value, wrap(index.value + 1), wrap(index.value - 1)]);
}
function start() {
  stop();
  if (count.value > 1 && !byHand) timer = setInterval(() => { if (!paused && !document.hidden && !moving.value) show(index.value + 1); }, props.interval);
}
function stop() { clearInterval(timer); timer = null; }
function picked(n) { byHand = true; stop(); show(n); }
function go(step) { picked(index.value + step); }
// a new list (not just the same one again): stay on the photo shown if it's still there
watch(() => props.photos.join("\n"), (now, before) => {
  if (!count.value) { index.value = 0; return; }
  const was = (before || "").split("\n")[index.value];
  const at = was ? props.photos.indexOf(was) : -1;
  const keep = at >= 0 ? at : Math.min(index.value, count.value - 1);
  loaded.value = new Set();
  show(keep);
  start();
});
onMounted(() => { loaded.value = new Set([0, 1, Math.max(0, count.value - 1)]); start(); });
onBeforeUnmount(() => { stop(); clearTimeout(settleTimer); });

// ---- drag / swipe: the photo follows the pointer with its neighbour beside it; far enough
// (or a quick flick) slides the neighbour in, else both slide back
const drag = ref(null);      // { id, x, y, t, dx, sideways }
const offset = ref(0);       // px the photos are moved by
const sliding = ref(false);  // easing to where they end up (after letting go)
const still = ref(false);    // a moment with no transitions (swapping which photo is "current")
const moving = computed(() => !!drag.value?.sideways || sliding.value);
let settleTimer = 0;
const SLIDE_MS = 260;
function down(e) {
  if (count.value < 2 || e.button > 0 || e.target.closest("button") || sliding.value) return;
  drag.value = { id: e.pointerId, x: e.clientX, y: e.clientY, t: Date.now(), dx: 0, sideways: null };
}
function move(e) {
  const d = drag.value;
  if (!d || e.pointerId !== d.id) return;
  const dx = e.clientX - d.x;
  const dy = e.clientY - d.y;
  if (d.sideways === null && Math.abs(dx) + Math.abs(dy) > 6) {
    d.sideways = Math.abs(dx) > Math.abs(dy); // mostly up/down: let the page scroll instead
    if (d.sideways) box.value?.setPointerCapture?.(e.pointerId);
    else { drag.value = null; return; }
  }
  if (d.sideways) { d.dx = dx; offset.value = dx; }
}
function up(e) {
  const d = drag.value;
  if (!d || e.pointerId !== d.id) return;
  drag.value = null;
  if (!d.sideways) return;
  const width = box.value?.clientWidth || 200;
  const fast = Math.abs(d.dx) > 25 && Date.now() - d.t < 250;
  const step = Math.abs(d.dx) > width * 0.2 || fast ? (d.dx < 0 ? 1 : -1) : 0;
  sliding.value = true;
  offset.value = -step * width;   // all the way across, or back to where it was
  clearTimeout(settleTimer);
  settleTimer = setTimeout(() => {
    still.value = true;           // the neighbour is where the photo was: swap them without a fade
    if (step) picked(index.value + step);
    offset.value = 0;
    sliding.value = false;
    requestAnimationFrame(() => requestAnimationFrame(() => { still.value = false; }));
  }, SLIDE_MS);
}
// which photo is beside the current one while moving: the one in the direction it's dragged
const sideIndex = computed(() => (offset.value < 0 ? wrap(index.value + 1) : offset.value > 0 ? wrap(index.value - 1) : -1));
function styleOf(n) {
  if (!moving.value) return null;
  if (n === index.value) return { transform: `translateX(${offset.value}px)`, opacity: 1 };
  if (n === sideIndex.value && n !== index.value) {
    const from = offset.value < 0 ? "100%" : "-100%";
    return { transform: `translateX(calc(${from} + ${offset.value}px))`, opacity: 1 };
  }
  return { opacity: 0 };
}
function key(e) {
  if (e.key === "ArrowRight") { e.preventDefault(); go(1); }
  else if (e.key === "ArrowLeft") { e.preventDefault(); go(-1); }
}

// ---- where the photo came from: the site's icon, else its name
const noIcon = ref(new Set());   // icons the server doesn't have (shown as text)
const source = computed(() => props.sources[index.value] || null);
</script>

<template>
  <div ref="box" dir="ltr" class="slides" :class="{ many: count > 1, dragging: !!drag?.sideways, sliding, still, moving }"
       :tabindex="count > 1 ? 0 : undefined" :aria-label="count > 1 ? $t('{name}: photo {n} of {total}', { name: alt || $t('Photos'), n: index + 1, total: count }) : undefined"
       @mouseenter="paused = true" @mouseleave="paused = false" @keydown="key"
       @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up">
    <template v-if="count">
      <img v-for="(src, n) in photos" :key="src" :src="loaded.has(n) ? src : undefined" :alt="n === index ? alt : ''"
           :class="{ on: n === index }" :aria-hidden="n !== index" decoding="async" draggable="false" :style="styleOf(n)">
      <span v-if="source && SITE_NAMES[source]" class="src" :title="$t('From {site}', { site: SITE_NAMES[source] })">
        <img v-if="!noIcon.has(source)" :src="`/api/performers/site-icon/${source}`" alt="" @error="noIcon = new Set([...noIcon, source])">
        <span v-else>{{ SITE_NAMES[source] }}</span>
      </span>
      <template v-if="count > 1">
        <button type="button" class="arrow prev" :aria-label="$t('Previous photo')" @click="go(-1)"><Icon name="left" :size="26" /></button>
        <button type="button" class="arrow next" :aria-label="$t('Next photo')" @click="go(1)"><Icon name="right" :size="26" /></button>
        <span class="count" aria-hidden="true">{{ index + 1 }} / {{ count }}</span>
        <div class="dots" role="tablist" :aria-label="$t('Photos')">
          <button v-for="(src, n) in photos" :key="src" class="dot" :class="{ on: n === index }" role="tab" :aria-selected="n === index"
                  :aria-label="$t('Photo {n}', { n: n + 1 })" @click="picked(n)" />
        </div>
      </template>
    </template>
    <PerformerPlaceholder v-else :gender="gender" />
  </div>
</template>

<style scoped>
/* Portrait frame (ThePornDB photos are mostly 2:3); a photo of another shape
   is shown whole on the dark background instead of being cropped. */
.slides { position: relative; width: 14rem; aspect-ratio: 2 / 3; border-radius: var(--radius-lg); overflow: hidden; background: #0d0d10; flex-shrink: 0; }
.slides.many { touch-action: pan-y; cursor: grab; user-select: none; }
.slides.dragging { cursor: grabbing; }
.slides:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.slides > img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; opacity: 0; transition: opacity 1.2s ease; -webkit-user-drag: none; }
.slides > img.on { opacity: 1; }
/* moving by hand: no fade (the neighbour is there at once), the pictures follow the pointer;
   after letting go they ease into place */
.slides.moving > img { transition: none; }
.slides.sliding > img { transition: transform 0.26s ease; }
.slides.still > img { transition: none; }
.src { position: absolute; top: 0.4rem; inset-inline-start: 0.45rem; display: inline-flex; align-items: center; gap: 0.3rem; height: 1.5rem;
  min-width: 1.5rem; padding: 0.2rem; border-radius: 0.4rem; background: rgb(0 0 0 / 0.55); color: #fff; font-size: 0.68rem; font-weight: 650;
  pointer-events: auto; z-index: 1; }
.src img { width: 1.1rem; height: 1.1rem; display: block; border-radius: 0.2rem; }
.src span { padding: 0 0.25rem; }
.arrow { position: absolute; top: 50%; transform: translateY(-50%); width: 2.75rem; height: 3.5rem; display: grid; place-items: center; z-index: 1;
  border: 0; border-radius: var(--radius); background: rgb(0 0 0 / 0.45); color: #fff; cursor: pointer; opacity: 0; transition: opacity 0.15s, background 0.15s; }
.arrow.prev { inset-inline-start: 0.375rem; }
.arrow.next { inset-inline-end: 0.375rem; }
.arrow:hover { background: rgb(0 0 0 / 0.7); }
.slides:hover .arrow, .slides:focus-within .arrow { opacity: 1; }
.count { position: absolute; top: 0.4rem; inset-inline-end: 0.45rem; font-size: 0.7rem; font-weight: 650; color: #fff; background: rgb(0 0 0 / 0.45);
  border-radius: 999px; padding: 0.05rem 0.45rem; opacity: 0; transition: opacity 0.15s; pointer-events: none; z-index: 1; }
.slides:hover .count, .slides:focus-within .count { opacity: 1; }
/* Touch screens have no hover: keep the arrows and the count visible. */
@media (hover: none) { .arrow, .count { opacity: 1; } }
/* the dots: one row whatever the number (they get smaller, never wrap); each one's tap area is bigger than the dot */
.dots { position: absolute; inset-inline: 0; bottom: 0.35rem; display: flex; justify-content: center; flex-wrap: nowrap; padding: 0 0.5rem; z-index: 1; }
.dot { flex: 0 1 1.35rem; min-width: 0; height: 1.35rem; padding: 0; border: 0; background: none; cursor: pointer; display: grid; place-items: center; }
.dot::before { content: ""; width: min(0.8rem, 75%); aspect-ratio: 1; border-radius: 50%; background: rgb(255 255 255 / 0.5); box-shadow: 0 0 0 1px rgb(0 0 0 / 0.25); }
.dot.on::before { background: #fff; }
.dot:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; border-radius: 50%; }
@media (prefers-reduced-motion: reduce) { .slides > img, .slides.sliding > img { transition: none; } }
@media (max-width: 40rem) { .slides { width: 12rem; } }
</style>
