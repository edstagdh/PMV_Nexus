<script setup>
// Management -> Monitoring (3.17.13; was part of Stats -> Now): the app now -- CPU, memory, network,
// what's being worked on (every 5 s while the page is visible, GET /api/stats/machine), its memory
// in detail (GET /api/monitoring/memory: the app itself, the worker process for heavy jobs, FFmpeg,
// the limit) and the drives with the app's folders. Stats keeps the library and what's recorded over time.
import { t, formatNumber } from "../../lib/i18n.js";
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import { api } from "../../lib/api.js";
import { formatBytes, formatUptime } from "../../lib/format.js";

const live = ref(null);
const mem = ref(null);
const error = ref("");
async function load() {
  if (document.hidden) return;
  try {
    const [machine, memory] = await Promise.all([api("/api/stats/machine"), api("/api/monitoring/memory")]);
    live.value = machine; mem.value = memory; error.value = "";
  } catch (err) { error.value = err.message || t("Could not load the stats"); }
}
let timer = null;
onMounted(() => { load(); timer = setInterval(load, 5000); });
onBeforeUnmount(() => clearInterval(timer));

const m = computed(() => live.value?.machine || {});
const sys = computed(() => live.value?.system || {});
const FOLDER_NAMES = { app: t("The app"), database: t("Database and settings"), videos: t("Videos"), cache: t("Cache"),
  generated: t("Generated files"), performer_photos: t("Performer photos from the sites"), own_photos: t("Your own performer photos"),
  backups: t("Backups"), logs: t("Logs") };
const DRIVE_COLORS = ["#3b82f6", "#22c55e", "#f59e0b", "#a855f7", "#ec4899", "#14b8a6", "#ef4444", "#64748b"];
const driveColor = (i) => DRIVE_COLORS[i % DRIVE_COLORS.length];
const disks = computed(() => (sys.value.drives || []).map((d, i) => {
  const freePct = d.free_percent ?? (d.total_bytes ? Math.round((d.free_bytes / d.total_bytes) * 1000) / 10 : null);
  return { d, color: driveColor(i), freePct, pct: freePct == null ? 0 : Math.round(100 - freePct) };
}));
const app = computed(() => m.value.app || null);
const pct = (v) => (v == null ? "—" : `${v < 10 ? v.toFixed(1) : Math.round(v)}%`);
const workers = computed(() => Object.entries(sys.value.workers || {}).filter(([, n]) => n));
function rate(b) {
  if (b == null) return "—";
  if (b < 1024) return `${Math.round(b)} B/s`;
  if (b < 1024 ** 2) return `${(b / 1024).toFixed(b < 10240 ? 1 : 0)} KB/s`;
  return `${(b / 1024 ** 2).toFixed(1)} MB/s`;
}

// 3.17.13: memory
const MB = 1024 * 1024;
const mb = (v) => (v == null ? "—" : formatBytes(v * MB));
const u = computed(() => mem.value?.usage || {});
const limit = computed(() => mem.value?.limit_mb || 0);
const parts = computed(() => [
  { k: t("The app itself"), v: u.value.app, color: "#3b82f6" },
  { k: t("Worker process"), v: u.value.worker, color: "#a855f7" },
  { k: t("FFmpeg and other tools"), v: u.value.tools, color: "#f59e0b" },
]);
const scale = computed(() => Math.max(limit.value || 0, u.value.total || 0, 1));
const idle = computed(() => mem.value?.idle || {});
const wk = computed(() => mem.value?.worker || {});
function ago(ts) {
  if (!ts) return "—";
  const s = Math.max(0, Date.now() / 1000 - ts);
  return s < 90 ? t("{n} s ago", { n: Math.round(s) }) : s < 5400 ? t("{n} min ago", { n: Math.round(s / 60) }) : t("{n} h ago", { n: formatNumber(Math.round(s / 3600)) });
}
</script>

<template>
  <div class="page stats">
    <p v-if="error" class="error-text">{{ error }}</p>
    <!-- Live -->
    <section class="card panel">
      <h2><span class="dot" aria-hidden="true" />{{ $t("Right now") }} <span class="muted small">{{ $t("Live figures update every 5 s.") }}</span></h2>
      <div class="live-grid">
        <!-- Machine total (grey) with this app's part of it (colour) inside the same bar. -->
        <div class="gauge"><span class="k">CPU</span>
          <span class="v">{{ pct(app?.cpu_percent) }} <small class="of">{{ $t("this app") }}</small></span>
          <div class="meter two"><span class="all" :style="{ width: `${m.cpu_percent || 0}%` }" /><span class="mine" :style="{ width: `${app?.cpu_percent || 0}%` }" /></div>
          <span class="s">{{ $t("Whole machine {percent}", { percent: pct(m.cpu_percent) }) }}<template v-if="app?.helpers?.count"> · FFmpeg ×{{ app.helpers.count }} {{ pct(app.helpers.cpu_percent) }}</template></span></div>
        <div class="gauge"><span class="k">{{ $t("Memory") }}</span>
          <span class="v">{{ app ? formatBytes(app.memory_bytes) : "—" }} <small class="of">{{ $t("this app") }}</small></span>
          <div class="meter two"><span class="all" :style="{ width: `${m.memory?.percent || 0}%` }" /><span class="mine" :style="{ width: `${app?.memory_percent || 0}%` }" /></div>
          <span class="s">{{ app ? $t("{percent} of the memory", { percent: pct(app.memory_percent) }) + " · " : "" }}{{ $t("whole machine {usage}", { usage: m.memory ? $t("{percent}% ({used} of {total})", { percent: Math.round(m.memory.percent), used: formatBytes(m.memory.used), total: formatBytes(m.memory.total) }) : "—" }) }}</span></div>
        <div class="gauge"><span class="k">{{ $t("Network") }}</span><span class="v small-v">↓ {{ rate(m.net?.rx_per_s) }}</span><span class="s">↑ {{ rate(m.net?.tx_per_s) }} · {{ $t("whole machine") }}</span></div>
        <div class="gauge"><span class="k">{{ $t("App") }}</span><span class="v small-v">{{ $t("running {time}", { time: formatUptime(sys.uptime_seconds) }) }}</span>
          <span class="s">{{ $t("database {size}", { size: formatBytes(sys.database_size_bytes) }) }}<template v-if="app?.self"> · {{ $t("app itself {cpu} CPU, {memory}", { cpu: pct(app.self.cpu_percent), memory: formatBytes(app.self.memory_bytes) }) }}</template></span></div>
      </div>
      <div class="workers">
        <span v-if="!workers.length" class="muted small">{{ $t("Nothing is being worked on.") }}</span>
        <span v-for="[k, n] in workers" :key="k" class="pill pill-accent">{{ k.replace(/_/g, " ") }}: {{ n === true ? $t("yes") : n }}</span>
        <span v-for="d in m.downloading || []" :key="d.title" class="pill">⬇ {{ d.title }} {{ d.percent != null ? `${Math.round(d.percent)}%` : "" }} {{ d.speed }}</span>
      </div>
    </section>

    <!-- 3.16.0: the drives with the app's folders -->
    <section class="card panel">
      <h2>{{ $t("Drives") }} <span class="muted small">{{ $t("every drive with a folder of the app on it") }}</span></h2>
      <p v-if="!disks.length" class="muted small">—</p>
      <div v-for="x in disks" :key="x.d.key" class="disk">
        <div class="disk-head"><span class="drive"><i :style="{ background: x.color }" aria-hidden="true" /><strong class="mono">{{ x.d.mount }}</strong></span>
          <span class="muted"><strong :class="{ low: x.freePct != null && x.freePct < 15 }">{{ $t("{percent}% free", { percent: x.freePct ?? "—" }) }}</strong>
          · {{ $t("{done} of {total}", { done: formatBytes(x.d.free_bytes), total: formatBytes(x.d.total_bytes) }) }}</span></div>
        <div class="meter"><span :class="{ full: x.pct > 90 }" :style="{ width: `${x.pct}%`, background: x.pct > 90 ? undefined : x.color }" /></div>
        <div class="folders"><span v-for="f in x.d.folders" :key="f.key" class="pill" :title="f.path">{{ FOLDER_NAMES[f.key] || f.key }}</span></div>
      </div>
    </section>


    <!-- 3.17.13: memory -->
    <section class="card panel">
      <h2>{{ $t("Memory") }} <span class="muted small">{{ $t("the app, its worker process and the tools it runs") }}</span></h2>
      <div class="live-grid">
        <div class="gauge"><span class="k">{{ $t("In use") }}</span>
          <span class="v">{{ mb(u.total) }}</span>
          <span class="s">{{ limit ? $t("limit {limit} · heavy work waits from {at}", { limit: mb(limit), at: mb(limit * (mem?.tight_at || 0.8)) }) : $t("no limit (Server Settings → Background work)") }}</span></div>
        <div class="gauge"><span class="k">{{ $t("Library") }}</span>
          <span class="v small-v">{{ idle.library_in_memory ? $t("in memory") : $t("not in memory") }}</span>
          <span class="s">{{ idle.library_in_memory ? (mem?.unload_idle_minutes ? $t("leaves memory after {n} min without use", { n: mem.unload_idle_minutes }) : $t("always kept in memory")) : $t("left {when}; read again when needed", { when: ago(idle.unloaded_at) }) }}</span></div>
        <div class="gauge"><span class="k">{{ $t("Worker process") }}</span>
          <span class="v small-v">{{ wk.inside_app ? $t("couldn't start") : wk.running ? (wk.jobs ? $t("working") : $t("waiting")) : $t("closed") }}</span>
          <span class="s">{{ wk.running ? $t("closes after {n} s without work", { n: Math.round(wk.closes_after || 60) }) : $t("started when a heavy job needs it") }}<template v-if="wk.lost"> · {{ $t("{n} ended unexpectedly", { n: wk.lost }) }}</template></span></div>
        <div class="gauge"><span class="k">{{ $t("Restart when idle") }}</span>
          <span class="v small-v">{{ mem?.restart_idle_above_mb ? $t("above {n}", { n: mb(mem.restart_idle_above_mb) }) : $t("off") }}</span>
          <span class="s">{{ mem?.restart_idle_above_mb && !mem?.can_restart ? $t("not possible: the app wasn't started with run.py") : $t("unused for {n}", { n: formatUptime(idle.idle_seconds || 0) }) }}</span></div>
      </div>
      <div class="memory-bar" role="img" :aria-label="$t('Memory')">
        <span v-for="p in parts" :key="p.k" :style="{ width: `${((p.v || 0) / scale) * 100}%`, background: p.color }" />
        <i v-if="limit" class="limit" :style="{ insetInlineStart: `${(limit / scale) * 100}%` }" />
      </div>
      <div class="legend">
        <span v-for="p in parts" :key="p.k"><i :style="{ background: p.color }" aria-hidden="true" />{{ p.k }} <strong>{{ mb(p.v) }}</strong></span>
      </div>
      <p v-if="wk.inside_app" class="warn-text" :title="wk.error">{{ $t("The worker process couldn't be started ({error}): heavy jobs run inside the app for now, using more of its memory. It's tried again every 10 minutes.", { error: wk.error }) }}</p>
      <p v-if="mem?.waiting" class="warn-text">{{ $t("Memory is near its limit: new heavy work waits until it's lower.") }}</p>
      <p v-if="idle.busy" class="muted small note">{{ $t("Not idle: {why}.", { why: idle.busy }) }}</p>
    </section>
  </div>
</template>

<style scoped>
.top { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.views { margin-bottom: 0.25rem; }
.small-seg { margin-inline-start: auto; display: inline-flex; gap: 0.25rem; }
.drive { display: inline-flex; align-items: center; gap: 0.45rem; }
.drive i { width: 0.7rem; height: 0.7rem; border-radius: 3px; display: inline-block; }
.folders { display: flex; flex-wrap: wrap; gap: 0.3rem; margin-top: 0.15rem; }
.folders .pill { font-size: 0.72rem; }
.seg { display: flex; gap: 0.25rem; flex-wrap: wrap; }
.small { font-size: 0.78rem; }
.panel { padding: 1rem 1.125rem; display: flex; flex-direction: column; gap: 0.75rem; min-width: 0; }
.panel h2 { font-size: 1rem; display: flex; align-items: center; gap: 0.5rem; margin: 0; }
h3 { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-dim); margin: 0 0 0.375rem; }
.dot { width: 0.55rem; height: 0.55rem; border-radius: 50%; background: var(--success); box-shadow: 0 0 0 3px color-mix(in srgb, var(--success) 25%, transparent); }
.live-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr)); gap: 0.75rem; }
.gauge { display: flex; flex-direction: column; gap: 0.2rem; }
.k { font-size: 0.72rem; color: var(--text-dim); text-transform: uppercase; letter-spacing: 0.04em; }
.v { font-size: 1.45rem; font-weight: 750; font-variant-numeric: tabular-nums; }
.v.small-v { font-size: 1.05rem; }
.v.bad { color: var(--danger); }
.s { font-size: 0.75rem; color: var(--text-2); }
.meter { height: 0.4rem; border-radius: 999px; background: var(--panel-hover); overflow: hidden; }
.meter span { display: block; height: 100%; background: var(--accent); transition: width 0.6s ease; }
.meter span.full { background: var(--danger); }
.disk { display: flex; flex-direction: column; gap: 0.25rem; font-size: 0.82rem; }
.disk-head { display: flex; justify-content: space-between; gap: 1rem; }
.workers { display: flex; flex-wrap: wrap; gap: 0.375rem; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr)); gap: 0.75rem; }
.stat { padding: 0.75rem 0.875rem; display: flex; flex-direction: column; gap: 0.15rem; }
.charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 26rem), 1fr)); gap: 1rem; }
.note { margin: 0; }
.lists { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr)); gap: 1rem 1.5rem; }
.list.wide { grid-column: span 2; }
@media (max-width: 40rem) { .list.wide { grid-column: auto; } }
.toplist { margin: 0; padding-inline-start: 1.25rem; display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.84rem; }
.toplist li a { font-weight: 600; color: var(--text); margin-inline-end: 0.4rem; }
/* A long title wraps in its own column; the time and plays stay on the right, on its first line (3.4.0). */
.toplist .row { display: flex; align-items: baseline; gap: 0.75rem; }
.toplist .what { flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere; }
.toplist .n { flex: none; white-space: nowrap; font-variant-numeric: tabular-nums; color: var(--text-2); font-size: 0.78rem; }
.bar-row { display: grid; grid-template-columns: minmax(0, 8rem) 1fr auto; gap: 0.5rem; align-items: center; font-size: 0.8rem; padding: 0.1rem 0; }
.bar-row .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bar { height: 0.45rem; background: var(--panel-hover); border-radius: 999px; overflow: hidden; }
.bar span { display: block; height: 100%; background: var(--accent); }
.bar-row .n { font-variant-numeric: tabular-nums; color: var(--text-2); }
.of { font-size: 0.72rem; font-weight: 500; color: var(--text-2); }
.meter.two { position: relative; }
.meter.two span { position: absolute; inset-inline-start: 0; top: 0; bottom: 0; }
.meter.two .all { background: var(--border-strong); }
.meter.two .mine { background: var(--accent); }
.disk-head strong { color: var(--text); }
.disk-head strong.low { color: var(--danger); }
.memory-bar { position: relative; display: flex; height: 0.7rem; border-radius: 999px; background: var(--panel-hover); overflow: hidden; }
.memory-bar span { display: block; height: 100%; transition: width 0.6s ease; }
.memory-bar .limit { position: absolute; top: 0; bottom: 0; width: 2px; background: var(--danger); }
.legend { display: flex; flex-wrap: wrap; gap: 0.4rem 1rem; font-size: 0.8rem; color: var(--text-2); }
.legend i { display: inline-block; width: 0.65rem; height: 0.65rem; border-radius: 3px; margin-inline-end: 0.35rem; vertical-align: -0.05rem; }
.legend strong { color: var(--text); font-variant-numeric: tabular-nums; }
.warn-text { color: var(--warning, #f59e0b); font-size: 0.85rem; margin: 0; }
</style>
