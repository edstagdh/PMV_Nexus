<script setup>
// The Radar page's player (4.0.0): plays a PMVHaven video straight from PMVHaven -- its HLS
// streams through hls.js (Safari: built in), with the qualities PMVHaven made, or the original
// file. Deliberately not the library's player: its own look, so it's never mistaken for yours.
import { t } from "../../lib/i18n.js";
import { ref, onMounted, onBeforeUnmount, watch } from "vue";

const props = defineProps({
  video: { type: Object, required: true },
  autoplay: { type: Boolean, default: true },
  startQuality: { type: String, default: "auto" },   // auto | highest | lowest
});
const el = ref(null);
const levels = ref([]);          // [{index, height}]
const quality = ref("auto");     // "auto" | level index (string) | "original"
const problem = ref("");
let hls = null;

const native = () => !!el.value?.canPlayType("application/vnd.apple.mpegurl");

function stop() {
  try { hls?.destroy(); } catch { /* gone */ }
  hls = null;
}

async function playHls() {
  stop();
  problem.value = "";
  const v = el.value;
  if (!props.video.hls) { playOriginal(); return; }
  // hls.js first wherever it works (its quality list); the browser's own HLS only without it
  // (iPhone Safari) -- recent Chrome also says it can play HLS, but without the quality choice.
  const { default: Hls } = await import("hls.js/light");
  if (!Hls.isSupported()) {
    if (native()) {
      v.src = props.video.hls;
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
  hls.on(Hls.Events.ERROR, (_e, data) => {
    if (!data.fatal) return;
    if (data.type === Hls.ErrorTypes.MEDIA_ERROR) { hls.recoverMediaError(); return; }
    stop();
    problem.value = t("PMVHaven's streams couldn't be played here (the site may not allow it, or the connection failed).");
  });
  hls.loadSource(props.video.hls);
  hls.attachMedia(v);
}

function playOriginal() {
  stop();
  problem.value = "";
  quality.value = "original";
  const v = el.value;
  if (!props.video.original) { problem.value = t("PMVHaven doesn't offer this video's file."); return; }
  v.src = props.video.original;
  if (props.autoplay) v.play().catch(() => {});
}

function setQuality(value) {
  const at = el.value?.currentTime || 0;
  if (value === "original") {
    playOriginal();
  } else {
    if (quality.value === "original" || !hls) {
      quality.value = value;
      playHls().then(() => { if (el.value) el.value.currentTime = at; });
      return;
    }
    hls.currentLevel = value === "auto" ? -1 : Number(value);
  }
  quality.value = value;
}

// the original file (or the browser's own HLS) failing: say so, with the other ways to watch it
function onError() {
  if (hls || !el.value?.error) return;   // hls.js reports its own errors (above)
  problem.value = quality.value === "original"
    ? t("PMVHaven's file couldn't be played here (the site may not allow it, or the connection failed).")
    : t("PMVHaven's streams couldn't be played here (the site may not allow it, or the connection failed).");
}

onMounted(playHls);
watch(() => props.video.id, () => { levels.value = []; quality.value = "auto"; playHls(); });
onBeforeUnmount(() => { stop(); if (el.value) { el.value.removeAttribute("src"); el.value.load(); } });
</script>

<template>
  <div class="rplayer">
    <video ref="el" class="rvideo" controls playsinline :poster="video.thumbnail || undefined" preload="metadata" @error="onError" />
    <div class="rbar">
      <span class="src"><span class="dot" />{{ $t("Streaming from PMVHaven") }}</span>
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
.rvideo { display: block; width: 100%; max-height: 70vh; aspect-ratio: 16 / 9; background: #000; }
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
