<script setup>
// Admin -> Scheduler: background jobs (duplicate scan, repair, site sync,
// backups, ...) on a schedule or on demand. The job types come from the
// server's JOB_REGISTRY (GET /api/scheduler/job-types).
import { t, tn, formatNumber, locale } from "../../lib/i18n.js";
import { askConfirm } from "../../stores/confirm.js";
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import Icon from "../../components/Icon.vue";
import ModalDialog from "../../components/ModalDialog.vue";
import FolderPicker from "../../components/admin/FolderPicker.vue";
import { api } from "../../lib/api.js";
import { formatDateTime } from "../../lib/format.js";
import { toast } from "../../stores/toast.js";
import { session, savePref } from "../../stores/session.js";

const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "");
const DAY_NAMES = { monday: t("Monday"), tuesday: t("Tuesday"), wednesday: t("Wednesday"), thursday: t("Thursday"),
  friday: t("Friday"), saturday: t("Saturday"), sunday: t("Sunday") };
// short weekday names in the reader's language (2026-12-21 is a Monday)
const DAY_SHORT = Object.fromEntries(DAYS.map((d, i) => [d, new Date(2026, 11, 21 + i).toLocaleDateString(locale(), { weekday: "short" })]));
const listOf = (items) => { try { return new Intl.ListFormat(locale(), { style: "short", type: "conjunction" }).format(items); } catch { return items.join(", "); } };
const dayList = (days) => (days?.length === 7 ? t("every day") : days?.length === 5 && !days.includes("saturday") && !days.includes("sunday")
  ? t("weekdays") : listOf((days || []).map((d) => DAY_SHORT[d] || cap(d))));

const types = ref([]);
const jobs = ref(null);
const error = ref("");
const history = ref({}); // job id -> runs (array) | "loading" | error text
const openDetails = ref(new Set()); // run ids whose detail lines are shown
const dialog = ref(null); // { job? }
const form = ref({});
const formError = ref("");
const busy = ref(false);
let pollTimer = null;

const typeOf = (key) => types.value.find((ty) => ty.job_type === key);

async function load() {
  clearTimeout(pollTimer);
  try {
    jobs.value = await api("/api/scheduler/jobs");
    error.value = "";
    for (const id of Object.keys(history.value)) loadHistory(id);
  } catch (err) {
    error.value = err.message || t("Could not load the jobs");
  }
  // Keep the list fresh while something runs, so finishing shows up.
  if (jobs.value?.some((j) => j.running)) pollTimer = setTimeout(load, 2000);
}
onMounted(async () => {
  try { types.value = await api("/api/scheduler/job-types"); } catch { types.value = []; }
  load();
});
onBeforeUnmount(() => clearTimeout(pollTimer));

// One time (3.2.0): "2026-11-14T02:00", the server's local time.
function onceText(at) {
  const d = at ? new Date(at) : null;
  return d && !Number.isNaN(d.getTime()) ? d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "?";
}
function tomorrowAt(hhmm) {
  const d = new Date(); d.setDate(d.getDate() + 1);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${hhmm}`;
}
// 4.2.0: several times a day, days of the week / month, a window for "every few hours", skipped dates
function describe(job) {
  const c = job.schedule_config || {};
  const skip = c.skip_dates?.length ? ` · ${tn("skips 1 date", "skips {n} dates", c.skip_dates.length)}` : "";
  if (job.schedule_mode === "advanced") return t("Cron: {expression}", { expression: c.expression || "?" }) + skip;
  const times = listOf(c.times || [c.time || "?"]);
  if (c.kind === "interval_hours") {
    let text = tn("Every hour", "Every {n} hours", c.hours || 0);
    if (c.window) text += ` ${t("from {start} to {end}", c.window)}`;
    if (c.days?.length) text += ` · ${dayList(c.days)}`;
    return text + skip;
  }
  if (c.kind === "weekly") return t("{days} at {times}", { days: cap(dayList(c.days || [c.day])), times }) + skip;
  if (c.kind === "monthly") return t("Day {days} of each month at {times}", { days: listOf((c.days_of_month || []).map(String)), times }) + skip;
  if (c.kind === "once") return t("Once, {when}", { when: onceText(c.at) });
  return t("Daily at {time}", { time: times }) + skip;
}
const RUN_STATUS = { success: t("success"), failed: t("failed"), interrupted: t("interrupted"), blocked: t("blocked"),
  cancelled: t("cancelled"), running: t("running") };
const STATUS_PILL = { success: "pill-ok", failed: "pill-bad", interrupted: "pill-warn", blocked: "pill-warn", cancelled: "pill-warn", running: "pill-accent" };
function duration(r) {
  if (!r.finished_at) return "";
  const s = Math.max(0, Math.round(r.finished_at - r.started_at));
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`;
}
/** result_summary is JSON for a normal run, or plain text (blocked/interrupted). */
function summary(r) {
  if (!r.result_summary) return { text: "", lines: [] };
  try {
    const obj = JSON.parse(r.result_summary);
    if (!obj || typeof obj !== "object") return { text: r.result_text || String(obj), lines: [] };
    const lines = Array.isArray(obj.verbose_log) ? obj.verbose_log : [];
    // 3.7.0: the server's wording in the reader's language (result_text), else the raw keys.
    const text = r.result_text || Object.entries(obj).filter(([k]) => k !== "verbose_log")
      .map(([k, v]) => `${k.replace(/_/g, " ")}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ");
    return { text, lines };
  } catch {
    return { text: r.result_text || r.result_summary, lines: [] };
  }
}

async function stopJob(job) {
  if (!(await askConfirm(t("Stop “{title}”?", { title: job.name }) + " " + t("What it has done so far is kept."), { ok: t("Stop"), danger: true }))) return;
  try { await api(`/api/library/activity/${job.progress.id}/stop`, { method: "POST" }); toast(t("Stopping “{name}”…", { name: job.name })); load(); }
  catch (err) { toast(err.message || t("Could not stop it"), { type: "error" }); }
}

async function loadHistory(id) {
  if (!Array.isArray(history.value[id])) history.value = { ...history.value, [id]: "loading" };
  try {
    const runs = await api(`/api/scheduler/jobs/${id}/runs`);
    history.value = { ...history.value, [id]: runs };
  } catch (err) {
    history.value = { ...history.value, [id]: err.message || t("Could not load the history") };
  }
}
function toggleHistory(id) {
  if (id in history.value) { const h = { ...history.value }; delete h[id]; history.value = h; }
  else loadHistory(id);
}
function toggleDetails(runId) {
  const s = new Set(openDetails.value);
  s.has(runId) ? s.delete(runId) : s.add(runId);
  openDetails.value = s;
}

async function runNow(job) {
  try { await api(`/api/scheduler/jobs/${job.id}/run-now`, { method: "POST" }); toast(t("Started {name}", { name: job.name })); }
  catch (err) { toast(err.message || t("Could not start the job"), { type: "error" }); }
  load();
}
async function setEnabled(job, on) {
  try { await api(`/api/scheduler/jobs/${job.id}`, { method: "PATCH", body: { enabled: on } }); }
  catch (err) { toast(err.message || t("Could not change the job"), { type: "error" }); }
  load();
}
async function remove(job) {
  if (!(await askConfirm(t("Delete the job “{name}” and its history?", { name: job.name }), { ok: t("Delete"), danger: true }))) return;
  try { await api(`/api/scheduler/jobs/${job.id}`, { method: "DELETE" }); toast(t("Job deleted")); }
  catch (err) { toast(err.message || t("Could not delete the job"), { type: "error" }); }
  load();
}

function openDialog(job = null) {
  const c = job?.schedule_config || {};
  form.value = {
    job_type: job?.job_type || types.value[0]?.job_type || "",
    name: job?.name || "",
    enabled: job ? job.enabled : true,
    mode: job?.schedule_mode || "simple",
    kind: c.kind || "daily",
    times: [...(c.times || [c.time || "03:00"])],
    hours: c.hours || 6,
    days: [...(c.days || (c.day ? [c.day] : ["monday"]))],
    dom: [...(c.days_of_month || [1])],
    window: !!c.window,
    winStart: c.window?.start || "08:00",
    winEnd: c.window?.end || "23:00",
    idays: [...(c.kind === "interval_hours" ? c.days || [] : [])],
    skip: [...(c.skip_dates || [])],
    skipAdd: "",
    expression: c.expression || "0 3 * * *",
    at: c.at || tomorrowAt("03:00"),
    verbose: !!job?.job_config?.verbose_logging,
    // a backup job's options (3.8.0, backend/backup_jobs.py)
    b_include: [...(job?.job_config?.include || [])],
    b_keep: job?.job_config?.keep ?? backupOpts.value?.default_keep ?? 7,
    b_copy: [...(job?.job_config?.copy_to || [])],
    b_upload: (job?.job_config?.upload || "") === "filester",
    b_split: job?.job_config?.split_gb || 0,
  };
  formError.value = "";
  dialog.value = { job };
}
const nameTouched = ref(false);
// 3.8.0: a backup job's options
const backupOpts = computed(() => typeOf("backup")?.options || null);
const picking = ref(false);
const SECRET_PARTS = ["secrets", "videos"];   // never uploaded to Filester
function partDisabled(key) { return form.value.b_upload && SECRET_PARTS.includes(key); }
function toggleUpload(on) {
  form.value.b_upload = on;
  if (on) {
    form.value.b_include = form.value.b_include.filter((k) => !SECRET_PARTS.includes(k));
    if (!form.value.b_split || form.value.b_split > backupOpts.value.upload_max_part_gb) form.value.b_split = backupOpts.value.upload_max_part_gb;
  }
}
function addCopyFolder(path) {
  picking.value = false;
  if (path && !form.value.b_copy.includes(path)) form.value.b_copy.push(path);
}
function backupText(job) {
  const c = job.job_config || {};
  if (!("include" in c)) return "";
  const parts = (c.include || []).map((k) => backupOpts.value?.parts.find((p) => p.key === k)?.label || k);
  const bits = [parts.length ? t("Database, settings + {parts}", { parts: parts.join(", ") }) : t("Database and settings"),
    t("keeps {n}", { n: c.keep || 7 })];
  if (c.copy_to?.length) bits.push(tn("copied to 1 more folder", "copied to {n} more folders", c.copy_to.length));
  if (c.upload) bits.push(t("uploaded to Filester"));
  return bits.join(" · ");
}
const defaultName = computed(() => typeOf(form.value.job_type)?.label || "");

// the dialog's lists (4.2.0)
function toggleIn(list, value) { const i = list.indexOf(value); i < 0 ? list.push(value) : list.splice(i, 1); }
function addTime() { const f = form.value; const last = f.times[f.times.length - 1] || "03:00"; const h = (Number(last.slice(0, 2)) + 6) % 24;
  f.times.push(`${String(h).padStart(2, "0")}${last.slice(2)}`); }
function addSkip() { const f = form.value; if (f.skipAdd && !f.skip.includes(f.skipAdd)) { f.skip.push(f.skipAdd); f.skip.sort(); } f.skipAdd = ""; }
const skipText = (d) => new Date(`${d}T12:00`).toLocaleDateString(locale(), { weekday: "short", day: "numeric", month: "short", year: "numeric" });

async function save() {
  const f = form.value;
  const times = [...new Set(f.times.filter(Boolean))];
  const skip = f.kind === "once" && f.mode === "simple" ? {} : f.skip.length ? { skip_dates: [...f.skip] } : {};
  const schedule_config = f.mode === "advanced" ? { expression: f.expression.trim(), ...skip }
    : f.kind === "interval_hours" ? { kind: f.kind, hours: Math.max(1, Math.round(Number(f.hours) || 6)),
      ...(f.window ? { window: { start: f.winStart, end: f.winEnd } } : {}), ...(f.idays.length ? { days: [...f.idays] } : {}), ...skip }
    : f.kind === "weekly" ? { kind: f.kind, days: [...f.days], times, ...skip }
    : f.kind === "monthly" ? { kind: f.kind, days_of_month: [...f.dom], times, ...skip }
    : f.kind === "once" ? { kind: "once", at: f.at || tomorrowAt("03:00") }
    : { kind: "daily", times, ...skip };
  const body = {
    name: f.name.trim() || defaultName.value,
    enabled: f.enabled,
    schedule_mode: f.mode,
    schedule_config,
    job_config: f.job_type === "duplicate_scan" ? { verbose_logging: f.verbose }
      : f.job_type === "backup" ? { include: f.b_include, keep: Math.round(Number(f.b_keep) || 7), copy_to: f.b_copy,
        upload: f.b_upload ? "filester" : "", split_gb: Number(f.b_split) || 0 }
      : {},
  };
  busy.value = true;
  formError.value = "";
  try {
    const job = dialog.value.job;
    if (job) await api(`/api/scheduler/jobs/${job.id}`, { method: "PATCH", body });
    else await api("/api/scheduler/jobs", { method: "POST", body: { job_type: f.job_type, ...body } });
    toast(job ? t("Job saved") : t("Job created"), { type: "success" });
    dialog.value = null;
    load();
  } catch (err) {
    formError.value = err.message || t("Could not save the job");
  } finally {
    busy.value = false;
  }
}

// ---- 4.2.0: views (cards / table / calendar) ----
const view = computed(() => session.prefs.schedulerView);
function setView(v) { savePref("schedulerView", v); if (v === "calendar") loadCal(); }
const VIEWS = [["cards", t("Cards"), "grid"], ["table", t("Table"), "table"], ["calendar", t("Calendar"), "calendar"]];

// One colour per kind of job (its place in the job types): the calendar and the table's dot.
const HUES = [205, 150, 30, 280, 340, 95, 185, 255, 0, 55, 310, 120, 230, 15, 170];
function hue(jobType) { const i = types.value.findIndex((ty) => ty.job_type === jobType); return HUES[(i < 0 ? 0 : i) % HUES.length]; }
const swatch = (jobType) => ({ "--hue": hue(jobType) });

const month = ref((() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); })());
const cal = ref(null);
const calError = ref("");
const pickedDay = ref("");
const dayKey = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const todayKey = dayKey(new Date());
// six weeks from the Monday on or before the 1st
const gridDays = computed(() => {
  const first = month.value;
  const start = new Date(first); start.setDate(1 - ((first.getDay() + 6) % 7));
  return Array.from({ length: 42 }, (_, i) => { const d = new Date(start); d.setDate(start.getDate() + i); return d; });
});
const monthTitle = computed(() => month.value.toLocaleDateString(locale(), { month: "long", year: "numeric" }));
const weekHead = DAYS.map((d) => DAY_SHORT[d]);
async function loadCal() {
  const days = gridDays.value;
  const start = new Date(days[0]).getTime() / 1000;
  const endDay = new Date(days[days.length - 1]); endDay.setHours(23, 59, 59);
  try {
    cal.value = await api(`/api/scheduler/calendar?start=${start}&end=${endDay.getTime() / 1000}`);
    calError.value = "";
  } catch (err) { calError.value = err.message || t("Could not load the calendar"); }
}
function moveMonth(n) {
  if (n === 0) { const d = new Date(); month.value = new Date(d.getFullYear(), d.getMonth(), 1); pickedDay.value = todayKey; }
  else month.value = new Date(month.value.getFullYear(), month.value.getMonth() + n, 1);
  loadCal();
}
// date -> [{ at, job, planned, status, trigger }] (runs that happened, then the ones due)
const entries = computed(() => {
  const out = {};
  if (!cal.value) return out;
  const jobs = Object.fromEntries(cal.value.jobs.map((j) => [j.id, j]));
  const add = (at, e) => { const k = dayKey(new Date(at * 1000)); (out[k] ||= []).push({ at, ...e }); };
  for (const r of cal.value.runs) if (jobs[r.job_id]) add(r.started_at, { job: jobs[r.job_id], planned: false, status: r.status, trigger: r.trigger, ended: r.finished_at });
  for (const p of cal.value.planned) if (jobs[p.job_id]) add(p.at, { job: jobs[p.job_id], planned: true });
  for (const k of Object.keys(out)) out[k].sort((a, b) => a.at - b.at);
  return out;
});
const legend = computed(() => {
  const seen = new Map();
  for (const list of Object.values(entries.value)) for (const e of list) seen.set(e.job.job_type, typeOf(e.job.job_type)?.label || e.job.job_type);
  return [...seen.entries()];
});
const CELL_MAX = 3;
const STATUS_MARK = { success: "✓", failed: "✕", interrupted: "!", blocked: "!", cancelled: "■", running: "●" };
const timeOf = (at) => new Date(at * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
const pickedTitle = computed(() => (pickedDay.value ? new Date(`${pickedDay.value}T12:00`).toLocaleDateString(locale(), { weekday: "long", day: "numeric", month: "long" }) : ""));
onMounted(() => { if (view.value === "calendar") loadCal(); });
</script>

<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1>{{ $t("Scheduler") }}</h1>
        <p><Tx msg="Runs background jobs on a schedule — or right away with “Run now”. Jobs that change files never run at the same time as each other. {b1} jobs are built in: change or disable them, they can't be deleted."><template #b1><strong>{{ $t("System") }}</strong></template></Tx></p>
      </div>
      <div class="head-acts">
        <div class="seg views" role="group" :aria-label="$t('View')">
          <button v-for="[key, label, icon] in VIEWS" :key="key" type="button" class="btn btn-sm" :class="{ 'btn-primary': view === key }"
                  :aria-pressed="view === key" :title="label" @click="setView(key)"><Icon :name="icon" :size="15" />{{ label }}</button>
        </div>
        <button class="btn btn-primary btn-sm" :disabled="!types.length" @click="openDialog()"><Icon name="plus" />{{ $t("Add job") }}</button>
      </div>
    </header>

    <p v-if="error" class="error-text">{{ error }}</p>
    <div v-else-if="!jobs" class="skeleton" style="height: 10rem; border-radius: var(--radius-lg)" />
    <div v-else-if="!jobs.length" class="card empty"><div class="empty-icon">🗓️</div><p>{{ $t("No jobs yet. Add one to run a task regularly.") }}</p></div>

    <!-- 4.2.0: the table -->
    <div v-if="view === 'table' && jobs?.length" class="card table-wrap">
      <table class="data-table jobs-table">
        <thead><tr><th>{{ $t("Name") }}</th><th>{{ $t("Task") }}</th><th>{{ $t("Schedule") }}</th><th>{{ $t("Next") }}</th>
          <th>{{ $t("Last") }}</th><th>{{ $t("Enabled") }}</th><th /></tr></thead>
        <tbody>
          <tr v-for="job in jobs" :key="job.id" :class="{ off: !job.enabled }">
            <td><span class="dot" :style="swatch(job.job_type)" />{{ job.name }}
              <span v-if="job.system" class="pill">{{ $t("System") }}</span>
              <span v-if="job.running" class="pill pill-accent">{{ job.progress?.percent != null ? `${Math.round(job.progress.percent)}%` : $t("Running…") }}</span></td>
            <td class="muted">{{ typeOf(job.job_type)?.label || job.job_type }}</td>
            <td>{{ job.enabled ? describe(job) : $t("Disabled") }}</td>
            <td class="nowrap">{{ job.enabled && job.next_run_at ? formatDateTime(job.next_run_at) : "—" }}</td>
            <td class="nowrap"><template v-if="job.last_run_at">{{ formatDateTime(job.last_run_at) }}
              <span class="pill" :class="STATUS_PILL[job.last_run_status]">{{ RUN_STATUS[job.last_run_status] || job.last_run_status }}</span></template>
              <template v-else>—</template></td>
            <td><label class="switch" :aria-label="$t('Enabled')"><input type="checkbox" :checked="job.enabled" @change="setEnabled(job, $event.target.checked)"></label></td>
            <td class="row-acts">
              <button class="btn btn-ghost btn-sm" :disabled="job.running" :title="$t('Run now')" :aria-label="$t('Run now')" @click="runNow(job)"><Icon name="play" :size="15" /></button>
              <button class="btn btn-ghost btn-sm" :title="$t('Edit')" :aria-label="$t('Edit')" @click="openDialog(job)"><Icon name="edit" :size="15" /></button>
              <button v-if="!job.system" class="btn btn-ghost btn-sm btn-danger" :disabled="job.running" :title="$t('Delete')" :aria-label="$t('Delete')" @click="remove(job)"><Icon name="trash" :size="15" /></button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 4.2.0: the calendar (what ran: solid, with how it ended; what's due: dashed) -->
    <section v-if="view === 'calendar' && jobs" class="card panel calendar">
      <div class="cal-head">
        <button class="btn btn-ghost btn-sm" :aria-label="$t('Previous month')" @click="moveMonth(-1)"><Icon name="left" :size="16" /></button>
        <h2>{{ monthTitle }}</h2>
        <button class="btn btn-ghost btn-sm" :aria-label="$t('Next month')" @click="moveMonth(1)"><Icon name="right" :size="16" /></button>
        <button class="btn btn-sm" @click="moveMonth(0)">{{ $t("Today") }}</button>
        <span style="flex: 1" />
        <span class="cal-key"><span class="ev ran" style="--hue: 210">{{ $t("ran") }}</span><span class="ev planned" style="--hue: 210">{{ $t("due") }}</span></span>
      </div>
      <p v-if="calError" class="error-text">{{ calError }}</p>
      <div class="cal-grid" role="grid" :aria-label="monthTitle">
        <div v-for="d in weekHead" :key="d" class="cal-wd" role="columnheader">{{ d }}</div>
        <button v-for="d in gridDays" :key="dayKey(d)" type="button" class="cal-day" role="gridcell"
                :class="{ other: d.getMonth() !== month.getMonth(), today: dayKey(d) === todayKey, picked: dayKey(d) === pickedDay }"
                @click="pickedDay = pickedDay === dayKey(d) ? '' : dayKey(d)">
          <span class="num">{{ d.getDate() }}</span>
          <span v-for="(e, i) in (entries[dayKey(d)] || []).slice(0, CELL_MAX)" :key="i" class="ev" :class="e.planned ? 'planned' : ['ran', e.status]"
                :style="swatch(e.job.job_type)" :title="`${timeOf(e.at)} ${e.job.name}`">
            <span v-if="!e.planned" class="mark">{{ STATUS_MARK[e.status] || "" }}</span>{{ timeOf(e.at) }} {{ e.job.name }}</span>
          <span v-if="(entries[dayKey(d)] || []).length > CELL_MAX" class="more">{{ $t("+{n} more", { n: entries[dayKey(d)].length - CELL_MAX }) }}</span>
        </button>
      </div>
      <div v-if="legend.length" class="cal-legend">
        <span v-for="[jt, label] in legend" :key="jt" class="leg"><span class="dot" :style="swatch(jt)" />{{ label }}</span>
      </div>
      <div v-if="pickedDay" class="cal-detail">
        <h3>{{ pickedTitle }}</h3>
        <p v-if="!(entries[pickedDay] || []).length" class="muted small">{{ $t("Nothing ran or is due this day.") }}</p>
        <div v-for="(e, i) in entries[pickedDay] || []" :key="i" class="cal-row">
          <span class="dot" :style="swatch(e.job.job_type)" />
          <span class="mono">{{ timeOf(e.at) }}</span>
          <span class="name">{{ e.job.name }}</span>
          <span v-if="e.planned" class="pill">{{ $t("due") }}</span>
          <span v-else class="pill" :class="STATUS_PILL[e.status]">{{ RUN_STATUS[e.status] || e.status }}</span>
          <span v-if="!e.planned" class="muted small">{{ e.trigger === "manual" ? $t("started by hand") : $t("on schedule") }}<template v-if="duration({ started_at: e.at, finished_at: e.ended })"> · {{ duration({ started_at: e.at, finished_at: e.ended }) }}</template></span>
        </div>
      </div>
    </section>

    <section v-for="job in view === 'cards' ? jobs || [] : []" :key="job.id" class="card panel job">
      <div class="panel-head">
        <div class="job-title">
          <h2>{{ job.name }}</h2>
          <span class="pill" :title="typeOf(job.job_type)?.category === 'invasive' ? $t('Changes files: never runs alongside other such jobs') : $t('Read-only')">{{ typeOf(job.job_type)?.label || job.job_type }}</span>
          <span v-if="job.system" class="pill" :title="$t('Built in: it can be changed or disabled, not deleted')">{{ $t("System") }}</span>
          <span v-if="job.running" class="pill pill-accent">{{ $t("Running…") }}</span>
        </div>
        <label class="switch"><input type="checkbox" :checked="job.enabled" @change="setEnabled(job, $event.target.checked)">{{ $t("Enabled") }}</label>
      </div>
      <div v-if="job.running && job.progress" class="live">
        <span><strong>{{ job.progress.stage || $t("Working…") }}</strong>
          <template v-if="job.progress.total"> · {{ $t("{done} of {total} done", { done: formatNumber(job.progress.done || 0), total: formatNumber(job.progress.total) }) }}</template>
          <template v-if="job.progress.percent != null"> · {{ Math.round(job.progress.percent) }}%</template>
          <span v-if="job.progress.detail" class="muted"> · {{ job.progress.detail }}</span></span>
        <div v-if="job.progress.percent != null" class="bar" role="progressbar" :aria-valuenow="Math.round(job.progress.percent)" aria-valuemin="0" aria-valuemax="100">
          <div :style="{ width: `${job.progress.percent}%` }" /></div>
        <span class="live-actions">
          <button v-if="job.progress.can_stop" class="btn btn-sm" @click="stopJob(job)"><Icon name="stop" :size="14" />{{ $t("Stop") }}</button>
          <span v-else-if="job.progress.stopped_by" class="muted small">{{ $t("Stopping…") }}</span>
          <router-link to="/tasks" class="small">{{ $t("All running work in Tasks") }}</router-link>
        </span>
      </div>
      <p class="meta">
        <span>{{ job.enabled ? describe(job) : job.schedule_config?.kind === "once" && job.last_run_at ? $t("Ran once (switch it on to run it again)") : $t("Disabled") }}</span>
        <span v-if="job.job_type === 'backup' && backupText(job)">{{ backupText(job) }}</span>
        <span v-if="job.enabled && job.next_run_at">{{ $t("Next: {time}", { time: formatDateTime(job.next_run_at) }) }}</span>
        <span v-if="job.last_run_at">{{ $t("Last: {time}", { time: formatDateTime(job.last_run_at) }) }}
          <span class="pill" :class="STATUS_PILL[job.last_run_status]">{{ RUN_STATUS[job.last_run_status] || job.last_run_status }}</span></span>
      </p>
      <div class="form-actions">
        <button class="btn btn-sm" :disabled="job.running" @click="runNow(job)"><Icon name="play" />{{ $t("Run now") }}</button>
        <button class="btn btn-ghost btn-sm" @click="openDialog(job)"><Icon name="edit" />{{ $t("Edit") }}</button>
        <button v-if="!job.system" class="btn btn-ghost btn-sm btn-danger" :disabled="job.running" @click="remove(job)"><Icon name="trash" />{{ $t("Delete") }}</button>
        <span style="flex: 1" />
        <button class="btn btn-ghost btn-sm" @click="toggleHistory(job.id)">{{ job.id in history ? $t("Hide history") : $t("History") }}</button>
      </div>
      <div v-if="job.id in history" class="history">
        <p v-if="history[job.id] === 'loading'" class="muted small">{{ $t("Loading…") }}</p>
        <p v-else-if="typeof history[job.id] === 'string'" class="error-text">{{ history[job.id] }}</p>
        <p v-else-if="!history[job.id].length" class="muted small">{{ $t("No runs yet.") }}</p>
        <template v-else>
          <div v-for="r in history[job.id]" :key="r.id" class="run">
            <div class="run-head">
              <span class="pill" :class="STATUS_PILL[r.status]">{{ r.status }}</span>
              <span>{{ formatDateTime(r.started_at) }}</span>
              <span class="muted">{{ r.trigger }}<template v-if="duration(r)"> · {{ duration(r) }}</template></span>
            </div>
            <template v-if="summary(r).text || summary(r).lines.length">
              <p v-if="summary(r).text" class="run-sum">{{ summary(r).text }}</p>
              <button v-if="summary(r).lines.length" class="btn btn-ghost btn-sm" @click="toggleDetails(r.id)">
                {{ openDetails.has(r.id) ? $t("Hide details") : $t("Show {n} detail lines", { n: summary(r).lines.length }) }}</button>
              <pre v-if="openDetails.has(r.id)" class="log mono scroll-thin">{{ summary(r).lines.join("\n") }}</pre>
            </template>
          </div>
        </template>
      </div>
    </section>

    <ModalDialog v-if="dialog" :title="dialog.job ? $t('Edit job') : $t('Add job')" @close="dialog = null">
      <form id="job-form" class="form" @submit.prevent="save">
        <label class="field">{{ $t("Task") }}
          <select v-model="form.job_type" class="select" :disabled="!!dialog.job">
            <option v-for="t in types" :key="t.job_type" :value="t.job_type">{{ t.label }}</option>
          </select>
          <small v-if="dialog.job" class="muted">{{ $t("The task can't be changed; add a new job instead.") }}</small>
        </label>
        <label class="field">{{ $t("Name") }}
          <input v-model="form.name" class="input" :placeholder="defaultName" @input="nameTouched = true">
        </label>
        <div class="field">{{ $t("Schedule") }}
          <div class="seg">
            <button type="button" class="btn btn-sm" :class="{ 'btn-primary': form.mode === 'simple' }" @click="form.mode = 'simple'">{{ $t("Simple") }}</button>
            <button type="button" class="btn btn-sm" :class="{ 'btn-primary': form.mode === 'advanced' }" @click="form.mode = 'advanced'">{{ $t("Cron") }}</button>
          </div>
        </div>
        <div v-if="form.mode === 'simple'" class="sched">
          <select v-model="form.kind" class="select" :aria-label="$t('How often')">
            <option value="daily">{{ $t("Every day") }}</option>
            <option value="weekly">{{ $t("On days of the week") }}</option>
            <option value="monthly">{{ $t("On days of the month") }}</option>
            <option value="interval_hours">{{ $t("Every few hours") }}</option>
            <option value="once">{{ $t("One time") }}</option>
          </select>
          <input v-if="form.kind === 'once'" v-model="form.at" class="input" type="datetime-local" :aria-label="$t('Date and time')" required>
          <label v-if="form.kind === 'interval_hours'" class="inline">{{ $t("every") }} <input v-model.number="form.hours" class="input input-num" type="number" min="1" max="168" :aria-label="$t('Hours')"> {{ $t("hours") }}</label>
        </div>
        <!-- 4.2.0 -->
        <div v-if="form.mode === 'simple' && (form.kind === 'weekly' || form.kind === 'interval_hours')" class="field">
          {{ form.kind === "weekly" ? $t("Days") : $t("Only on these days") }}
          <div class="daypick" role="group" :aria-label="$t('Days')">
            <button v-for="d in DAYS" :key="d" type="button" class="dchip" :class="{ on: (form.kind === 'weekly' ? form.days : form.idays).includes(d) }"
                    :aria-pressed="(form.kind === 'weekly' ? form.days : form.idays).includes(d)" :title="DAY_NAMES[d]"
                    @click="toggleIn(form.kind === 'weekly' ? form.days : form.idays, d)">{{ DAY_SHORT[d] }}</button>
          </div>
          <small v-if="form.kind === 'interval_hours'" class="muted">{{ $t("None picked: every day.") }}</small>
        </div>
        <div v-if="form.mode === 'simple' && form.kind === 'monthly'" class="field">{{ $t("Days of the month") }}
          <div class="dompick" role="group" :aria-label="$t('Days of the month')">
            <button v-for="n in 31" :key="n" type="button" class="dchip" :class="{ on: form.dom.includes(n) }" :aria-pressed="form.dom.includes(n)"
                    @click="toggleIn(form.dom, n)">{{ n }}</button>
          </div>
          <small class="muted">{{ $t("29, 30 and 31 run on the last day in shorter months.") }}</small>
        </div>
        <div v-if="form.mode === 'simple' && ['daily', 'weekly', 'monthly'].includes(form.kind)" class="field">{{ $t("Times") }}
          <div class="times">
            <span v-for="(tm, i) in form.times" :key="i" class="time-row">
              <input v-model="form.times[i]" class="input" type="time" :aria-label="$t('Time')" required>
              <button v-if="form.times.length > 1" type="button" class="btn btn-ghost btn-sm" :aria-label="$t('Remove')" @click="form.times.splice(i, 1)"><Icon name="x" :size="14" /></button>
            </span>
            <button v-if="form.times.length < 48" type="button" class="btn btn-sm" @click="addTime"><Icon name="plus" :size="14" />{{ $t("Add a time") }}</button>
          </div>
          <small class="muted">{{ $t("It runs at each of these times (the server's clock).") }}</small>
        </div>
        <div v-if="form.mode === 'simple' && form.kind === 'interval_hours'" class="field">
          <label class="switch"><input v-model="form.window" type="checkbox">{{ $t("Only between") }}</label>
          <span v-if="form.window" class="inline">
            <input v-model="form.winStart" class="input" type="time" :aria-label="$t('From')" required>
            {{ $t("and") }}
            <input v-model="form.winEnd" class="input" type="time" :aria-label="$t('To')" required>
          </span>
          <small class="muted">{{ form.window || form.idays.length
            ? $t("It runs at the start of the window and every few hours after it, up to the end (an end before the start goes past midnight).")
            : $t("Counted from the last run.") }}</small>
        </div>
        <div v-if="form.mode === 'advanced' || form.kind !== 'once'" class="field">{{ $t("Skip these dates") }}
          <div class="skip">
            <span v-for="(d, i) in form.skip" :key="d" class="skip-chip">{{ skipText(d) }}
              <button type="button" class="btn btn-ghost btn-sm" :aria-label="$t('Remove')" @click="form.skip.splice(i, 1)"><Icon name="x" :size="12" /></button></span>
            <span class="inline"><input v-model="form.skipAdd" class="input" type="date" :aria-label="$t('A date to skip')" @keydown.enter.prevent="addSkip">
              <button type="button" class="btn btn-sm" :disabled="!form.skipAdd" @click="addSkip"><Icon name="plus" :size="14" />{{ $t("Skip") }}</button></span>
          </div>
          <small class="muted">{{ $t("No runs on these days, e.g. while you're away.") }}</small>
        </div>
        <small v-if="form.mode === 'simple' && form.kind === 'once'" class="muted">{{ $t("Runs once at this time (the server's clock) and then switches itself off. A time that has passed runs within a minute.") }}</small>
        <div v-if="form.mode === 'advanced'" class="field">
          <input v-model="form.expression" class="input mono" placeholder="0 3 * * *" :aria-label="$t('Cron expression')" required>
          <small class="muted">{{ $t("minute hour day-of-month month day-of-week, server time — “0 3 * * *” is every day at 03:00, “0 */6 * * *” every 6 hours.") }}</small>
        </div>
        <label v-if="form.job_type === 'duplicate_scan'" class="switch"><input v-model="form.verbose" type="checkbox">{{ $t("Keep a detailed log of each run") }}</label>
        <template v-if="form.job_type === 'backup' && backupOpts">
          <div class="field">{{ $t("What goes in") }}
            <small class="muted">{{ $t("The database and settings always; tick what else.") }}</small>
            <label v-for="p in backupOpts.parts" :key="p.key" class="check" :class="{ dim: partDisabled(p.key) }"
              :title="partDisabled(p.key) ? $t('Never uploaded to Filester') : ''">
              <input v-model="form.b_include" type="checkbox" :value="p.key" :disabled="partDisabled(p.key)"> {{ p.label }}</label>
          </div>
          <label class="field">{{ $t("Keep") }}
            <input v-model.number="form.b_keep" class="input input-num" type="number" min="1" max="500">
            <small class="muted">{{ $t("How many of this job's backups stay — in the backups folder, in each copy folder and on Filester. Older ones of this job are deleted; nothing else is.") }}</small>
          </label>
          <div class="field">{{ $t("Also copy each backup to") }}
            <small class="muted">{{ $t("Other folders, e.g. an external drive or a network share. Each copy is checked byte for byte; a folder that can't be reached is reported, the others still get their copy.") }}</small>
            <div v-for="(c, i) in form.b_copy" :key="c" class="copy-row">
              <span class="mono">{{ c }}</span>
              <button type="button" class="btn btn-ghost btn-sm" :aria-label="$t('Remove')" @click="form.b_copy.splice(i, 1)"><Icon name="x" :size="14" /></button>
            </div>
            <button v-if="form.b_copy.length < backupOpts.max_copy_folders" type="button" class="btn btn-sm copy-add" @click="picking = true">
              <Icon name="plus" :size="14" />{{ $t("Add a folder") }}</button>
          </div>
          <div class="field">
            <label class="switch"><input :checked="form.b_upload" type="checkbox" @change="toggleUpload($event.target.checked)">{{ $t("Upload to Filester (a private folder)") }}</label>
            <small class="muted">{{ $t("Only encrypted with the backup password, never with the credentials or the videos, in parts Filester takes (up to {max} GB each). Filester deletes files nobody downloads for 45 days.", { max: backupOpts.upload_max_part_gb }) }}</small>
            <small v-if="form.b_upload && !backupOpts.password_set" class="error-text">{{ $t("Set a backup password on the Backups page first.") }}</small>
            <small v-if="form.b_upload && !backupOpts.filester_key_set" class="error-text">{{ $t("Add the Filester API key under Server Settings → Credentials first.") }}</small>
          </div>
          <label class="field">{{ $t("Part size (GB)") }}
            <input v-model.number="form.b_split" class="input input-num" type="number" step="0.1" min="0"
              :max="form.b_upload ? backupOpts.upload_max_part_gb : backupOpts.split_max_gb">
            <small class="muted">{{ form.b_upload
              ? $t("{min} to {max} GB with the upload.", { min: backupOpts.split_min_gb, max: backupOpts.upload_max_part_gb })
              : $t("0: as set on the Backups page; or {min} to {max} GB.", { min: backupOpts.split_min_gb, max: backupOpts.split_max_gb }) }}</small>
          </label>
        </template>
        <label class="switch"><input v-model="form.enabled" type="checkbox">{{ $t("Enabled") }}</label>
        <p v-if="formError" class="error-text">{{ formError }}</p>
      </form>
      <template #footer>
        <button class="btn" type="button" @click="dialog = null">{{ $t("Cancel") }}</button>
        <button class="btn btn-primary" type="submit" form="job-form" :disabled="busy">{{ busy ? $t("Saving…") : $t("Save") }}</button>
      </template>
    </ModalDialog>
    <FolderPicker v-if="picking" :title="$t('Copy each backup to')" @close="picking = false" @pick="addCopyFolder" />
  </div>
</template>

<style scoped>
.job { gap: 0.625rem; }
.job-title { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.job-title .pill { white-space: normal; overflow-wrap: anywhere; }
.meta { margin: 0; display: flex; flex-wrap: wrap; gap: 0.25rem 1.25rem; font-size: 0.82rem; color: var(--text-2); }
.history { border-top: 1px solid var(--border); padding-top: 0.625rem; display: flex; flex-direction: column; gap: 0.5rem; }
.run { display: flex; flex-direction: column; gap: 0.25rem; padding: 0.5rem 0.625rem; background: var(--panel-2); border-radius: var(--radius); }
.run-head { display: flex; gap: 0.625rem; align-items: center; flex-wrap: wrap; font-size: 0.82rem; }
.run-sum { margin: 0; font-size: 0.8rem; color: var(--text-2); overflow-wrap: anywhere; }
.run .btn { align-self: flex-start; }
.log { margin: 0; max-height: 18rem; overflow: auto; padding: 0.5rem; background: var(--bg); border-radius: var(--radius-sm); white-space: pre-wrap; }
.small { font-size: 0.8rem; margin: 0; }
.form { display: flex; flex-direction: column; gap: 0.875rem; }
.field { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.84rem; font-weight: 600; }
.field .input, .field .select, .field small { font-weight: 400; }
.seg { display: flex; gap: 0.25rem; }
.sched { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; }
.sched .select { width: auto; }
.sched .input[type="time"] { width: 8rem; }
.inline { display: inline-flex; align-items: center; gap: 0.5rem; font-size: 0.875rem; }
.live { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.84rem; padding: 0.5rem 0.625rem; border-radius: var(--radius);
  background: color-mix(in srgb, var(--accent) 7%, transparent); margin-bottom: 0.5rem; }
.live .bar { height: 0.375rem; border-radius: 999px; background: var(--panel-hover); overflow: hidden; max-width: 30rem; }
.live .bar div { height: 100%; background: var(--accent); transition: width 0.5s ease; }
.live .small { font-size: 0.76rem; align-self: flex-start; }
.live-actions { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.check { display: flex; align-items: center; gap: 0.5rem; font-weight: 400; }
.check.dim { opacity: 0.5; }
.copy-row { display: flex; align-items: center; gap: 0.5rem; font-weight: 400; font-size: 0.82rem; overflow-wrap: anywhere; }
.copy-add { align-self: flex-start; }
/* 4.2.0 */
.page-head { gap: 1rem; flex-wrap: wrap; }
.head-acts { display: flex; gap: 0.75rem; align-items: center; flex-wrap: wrap; }
.views .btn { gap: 0.35rem; }
.daypick, .dompick { display: flex; flex-wrap: wrap; gap: 0.25rem; font-weight: 400; }
.dompick { display: grid; grid-template-columns: repeat(7, 2.4rem); }
.dchip { min-width: 2.4rem; height: 2rem; border: 1px solid var(--border-strong); background: var(--panel-2); color: var(--text-2);
  border-radius: var(--radius-sm); font: 600 0.78rem var(--font); cursor: pointer; padding: 0 0.4rem; }
.dchip.on { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
.times { display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: center; font-weight: 400; }
.time-row { display: inline-flex; align-items: center; gap: 0.15rem; }
.time-row .input { width: 7.5rem; }
.inline .input[type="time"] { width: 7.5rem; }
.skip { display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: center; font-weight: 400; }
.skip-chip { display: inline-flex; align-items: center; gap: 0.15rem; padding-inline-start: 0.6rem; border-radius: 999px; background: var(--panel-2);
  border: 1px solid var(--border); font-size: 0.8rem; }
.skip .input[type="date"] { width: 10rem; }
.dot { display: inline-block; width: 0.6rem; height: 0.6rem; border-radius: 50%; background: hsl(var(--hue) 65% 55%); margin-inline-end: 0.45rem; vertical-align: middle; flex: none; }
.jobs-table tr.off td { opacity: 0.6; }
.jobs-table .pill { margin-inline-start: 0.35rem; }
.nowrap { white-space: nowrap; }
.row-acts { white-space: nowrap; text-align: end; }
.calendar { gap: 0.75rem; }
.cal-head { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.cal-head h2 { margin: 0; min-width: 11rem; text-align: center; font-size: 1.05rem; text-transform: capitalize; }
.cal-key { display: flex; gap: 0.5rem; }
.cal-key .ev { pointer-events: none; }
.cal-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 1px; background: var(--border); border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; }
.cal-wd { background: var(--panel-2); padding: 0.35rem 0.5rem; font-size: 0.72rem; font-weight: 650; color: var(--text-dim); text-transform: uppercase; }
.cal-day { background: var(--panel); min-height: 6.25rem; padding: 0.3rem; display: flex; flex-direction: column; gap: 2px; align-items: stretch;
  border: 0; text-align: start; font: inherit; color: inherit; cursor: pointer; min-width: 0; }
.cal-day:hover { background: var(--panel-hover); }
.cal-day.other { background: var(--bg); }
.cal-day.other .num, .cal-day.other .ev { opacity: 0.55; }
.cal-day.today .num { background: var(--accent); color: var(--accent-text, #fff); border-radius: 999px; padding: 0 0.4rem; }
.cal-day.picked { outline: 2px solid var(--accent); outline-offset: -2px; }
.num { font-size: 0.78rem; font-weight: 650; align-self: flex-start; margin-bottom: 2px; }
.ev { display: block; font-size: 0.7rem; line-height: 1.35; padding: 0 0.3rem; border-radius: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  border-inline-start: 3px solid hsl(var(--hue) 65% 55%); }
.ev.ran { background: hsl(var(--hue) 65% 55% / 0.2); }
.ev.planned { border: 1px dashed hsl(var(--hue) 65% 55%); border-inline-start-width: 3px; color: var(--text-2); }
.ev.failed .mark { color: var(--danger); }
.ev.success .mark { color: var(--success); }
.ev .mark { font-weight: 800; margin-inline-end: 0.2rem; }
.more { font-size: 0.68rem; color: var(--text-dim); padding-inline-start: 0.3rem; }
.cal-legend { display: flex; flex-wrap: wrap; gap: 0.35rem 1rem; font-size: 0.78rem; color: var(--text-2); }
.leg { display: inline-flex; align-items: center; }
.cal-detail { border-top: 1px solid var(--border); padding-top: 0.6rem; display: flex; flex-direction: column; gap: 0.35rem; }
.cal-detail h3 { margin: 0 0 0.2rem; font-size: 0.95rem; text-transform: capitalize; }
.cal-row { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; font-size: 0.84rem; }
.cal-row .name { font-weight: 600; }
@media (max-width: 40rem) { .cal-day { min-height: 3.5rem; } .ev { font-size: 0; height: 0.4rem; padding: 0; } .ev .mark { display: none; } }

</style>
