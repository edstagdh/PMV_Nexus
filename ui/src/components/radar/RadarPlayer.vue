<script setup>
// The Radar page's player (4.0.0): plays a PMVHaven video from PMVHaven -- its HLS streams
// through hls.js (Safari: built in), with the qualities PMVHaven made, or the original file.
// 4.1.0: inside the library's player (VideoPlayer "outside": its controls, its starting volume,
// no 720p / download / search-this-frame / picture-in-picture / speed); the bar under it says
// where the video comes from and chooses the quality. Doesn't start by itself unless My Settings
// -> Radar -> Play when opened is on.
// 4.0.2: a browser on the app's address may not be let into PMVHaven's storage (its CORS is for
// pmvhaven.com; the app's Content-Security-Policy allows a newly found host only after a reload).
// Then the same files play relayed by the app (routers/radar.py /via/...): "auto" tries
// PMVHaven first and switches once (remembered in this browser), "direct" / "app" always use one.
import { t } from "../../lib/i18n.js";
import { ref, computed, onBeforeUnmount, watch } from "vue";
import VideoPlayer from "../VideoPlayer.vue";

const props = defineProps({
  video: { type: Object, required: true },
  autoplay: { type: Boolean, default: false },
  startQuality: { type: String, default: "auto" },   // auto | highest | lowest
  playVia: { type: String, default: "auto" },        // auto | direct | app (Server Settings -> Radar)
});
const el = ref(null);             // the <video> inside the library player (its "ready")
const levels = ref([]);          // [{index, height}]
const quality = ref("auto");     // "auto" | level index (string) | "original"
const problem = ref("");
let hls = null;
let started = false;             // something played: a later error isn't about being let in

const VIA_KEY = "pmv-radar-via";
const remembered = () => { try { return localStorage.getItem(VIA_KEY) === "app"; } catch { return false; } };
const via = ref(props.playVia === "app" || (props.playVia === "auto" && remembered()) ? "app" : "direct");
const base = () => `/api/radar/${encodeURIComponent(props.video.id)}/via`;
const hlsUrl = () => via.value === "app"
  ? `${base()}/hls/${encodeURIComponent(props.video.hls.split("?")[0].split("/").pop())}` : props.video.hls;
const fileUrl = () => (via.value === "app" ? `${base()}/file` : props.video.original);
const relayed = computed(() => via.value === "app");

// not let in directly: once, the same thing through the app
function switchToApp() {
  if (props.playVia !== "auto" || via.value === "app" || started) return false;
  via.value = "app";
  try { localStorage.setItem(VIA_KEY, "app"); } catch { /* private mode */ }
  return true;
}

const native = () => !!el.value?.canPlayType("application/vnd.apple.mpegurl");

function stop() {
  try { hls?.destroy(); } catch { /* gone */ }
  hls = null;
}

async function playHls() {
  stop();
  problem.value = "";
  started = false;
  const v = el.value;
  if (!props.video.hls) { playOriginal(); return; }
  // hls.js first wherever it works (its quality list); the browser's own HLS only without it
  // (iPhone Safari) -- recent Chrome also says it can play HLS, but without the quality choice.
  const { default: Hls } = await import("hls.js/light");
  if (!Hls.isSupported()) {
    if (native()) {
      v.src = hlsUrl();
      if (props.autoplay) v.play().catch(() => {});
    } else playOriginal();
    return;
  }
  hls = new Hls({ capLevelToPlayerSize: props.startQuality === "auto", startLevel: -1 });
  hls.on(Hls.Events.MANIFEST_PARSED, (_e, data) => {
    levels.value = data.levels.map((l, index) => ({ index, height: l.height || 0, bitrate: l.bitrate }))
      .sort((a, b) => b.height - a.height);
    if (props.startQuality !== "auto" && levels.value.length) {
      const pick = props.startQuality === "highest" ? levels.value[0] : levels.value[levels.value.length - 1];
      hls.currentLevel = pick.index;
      quality.value = String(pick.index);
    }
    if (props.autoplay) v.play().catch(() => {});
  });
  hls.on(Hls.Events.FRAG_BUFFERED, () => { started = true; });
  hls.on(Hls.Events.ERROR, (_e, data) => {
    if (!data.fatal) return;
    if (data.type === Hls.ErrorTypes.MEDIA_ERROR) { hls.recoverMediaError(); return; }
    stop();
    if (switchToApp()) { playHls(); return; }
    problem.value = relayed.value
      ? t("PMVHaven's streams couldn't be played, also not through this server (PMVHaven didn't answer, or the connection failed).")
      : t("PMVHaven's streams couldn't be played here (the site may not allow it, or the connection failed).");
  });
  hls.loadSource(hlsUrl());
  hls.attachMedia(v);
}

function playOriginal() {
  stop();
  problem.value = "";
  started = false;
  quality.value = "original";
  const v = el.value;
  if (!props.video.original) { problem.value = t("PMVHaven doesn't offer this video's file."); return; }
  v.src = fileUrl();
  if (props.autoplay) v.play().catch(() => {});
}

// another source (streams <-> original file) goes on from the same place, playing if it was
function carryOn(at, playing) {
  const v = el.value;
  if (!v || (!at && !playing)) return;
  v.addEventListener("loadedmetadata", () => {
    if (at) v.currentTime = at;
    if (playing) v.play().catch(() => {});
  }, { once: true });
}

function setQuality(value) {
  const v = el.value;
  const at = v?.currentTime || 0;
  const playing = !!v && !v.paused;
  if (value === "original") {
    playOriginal();
    carryOn(at, playing);
  } else {
    if (quality.value === "original" || !hls) {
      quality.value = value;
      playHls().then(() => carryOn(at, playing));
      return;
    }
    hls.currentLevel = value === "auto" ? -1 : Number(value);
  }
  quality.value = value;
}

// the original file (or the browser's own HLS) failing: through the app once, else say so
function onError() {
  if (hls || !el.value?.error) return;   // hls.js reports its own errors (above)
  if (switchToApp()) {
    if (quality.value === "original") playOriginal(); else playHls();
    return;
  }
  problem.value = quality.value === "original"
    ? t("PMVHaven's file couldn't be played here (the site may not allow it, or the connection failed).")
    : t("PMVHaven's streams couldn't be played here (the site may not allow it, or the connection failed).");
}
function onPlaying() { started = true; }

function onReady(v) {
  el.value = v;
  v.preload = "metadata";
  v.poster = props.video.thumbnail || "";
  v.addEventListener("error", onError);
  v.addEventListener("playing", onPlaying);
  playHls();
}
watch(() => props.video.id, () => {
  levels.value = []; quality.value = "auto";
  if (!el.value) return;
  el.value.poster = props.video.thumbnail || "";
  playHls();
});
onBeforeUnmount(() => { stop(); if (el.value) { el.value.removeAttribute("src"); el.value.load(); } });
</script>

<template>
  <div class="rplayer">
    <VideoPlayer class="rvideo" outside :title="video.title" @ready="onReady" />
    <div class="rbar">
      <span class="src"><span class="dot" />{{ relayed ? $t("Streaming from PMVHaven, through this server") : $t("Streaming from PMVHaven") }}</span>
      <span style="flex: 1" />
      <label class="q">
        <span>{{ $t("Quality") }}</span>
        <select :value="quality" @change="setQuality($event.target.value)">
          <option value="auto">{{ $t("Automatic") }}</option>
          <option v-for="l in levels" :key="l.index" :value="String(l.index)">{{ l.height ? `${l.height}p` : $t("Stream {n}", { n: l.index + 1 }) }}</option>
          <option v-if="video.original" value="original">{{ $t("Original file") }}</option>
        </select>
      </label>
    </div>
    <div v-if="problem" class="rproblem">
      <p>{{ problem }}</p>
      <div class="acts">
        <button v-if="video.original && quality !== 'original'" class="rbtn" @click="playOriginal">{{ $t("Try the original file") }}</button>
        <a class="rbtn ghost" :href="video.page" target="_blank" rel="noopener noreferrer">{{ $t("Watch on PMVHaven") }}</a>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rplayer { position: relative; border-radius: 1rem; overflow: hidden; background: #000; box-shadow: 0 0 0 1px var(--r-line), 0 1rem 3rem -1rem var(--r-glow); }
.rvideo { border-radius: 0; }
.rvideo :deep(.skin) { --media-border-radius: 0; --media-accent-color: var(--r-accent); }
.rbar { display: flex; align-items: center; gap: 0.75rem; padding: 0.5rem 0.75rem; background: var(--r-panel); border-top: 1px solid var(--r-line); font-size: 0.8125rem; color: var(--r-text-dim); }
.src { display: inline-flex; align-items: center; gap: 0.4rem; }
.dot { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--r-accent); box-shadow: 0 0 0.5rem var(--r-accent); animation: pulse 2s ease-in-out infinite; }
.q { display: inline-flex; align-items: center; gap: 0.5rem; }
.q select { background: var(--r-bg); color: var(--r-text); border: 1px solid var(--r-line); border-radius: 0.5rem; padding: 0.25rem 0.5rem; font: inherit; }
.rproblem { position: absolute; inset: 0 0 2.6rem; display: grid; place-content: center; gap: 0.75rem; padding: 1.5rem; text-align: center;
  background: color-mix(in srgb, var(--r-bg) 88%, transparent); color: var(--r-text); }
.acts { display: flex; gap: 0.5rem; justify-content: center; flex-wrap: wrap; }
@keyframes pulse { 50% { opacity: 0.35; } }
@media (prefers-reduced-motion: reduce) { .dot { animation: none; } }
</style>
