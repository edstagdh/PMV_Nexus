<script setup>
// Radar (4.0.0, backend library_mixins/radar.py): new PMVHaven videos with your favourite
// performers, found by a daily Scheduler job. These are PMVHaven's videos, not yours: the page has
// its own colours (My Settings → Radar), plays straight from PMVHaven, and "Add to library"
// downloads one like any link.
import { t, locale, formatNumber } from "../lib/i18n.js";
import { ref, computed, onMounted, onBeforeUnmount, watch, nextTick } from "vue";
import { useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
import RadarPlayer from "../components/radar/RadarPlayer.vue";
import RadarWatch from "../components/radar/RadarWatch.vue";
import { ruleColor } from "../lib/radarColors.js";
import MultiSelect from "../components/MultiSelect.vue";
import { api } from "../lib/api.js";
import { session, savePref, hasPermission, RADAR_SORTS } from "../stores/session.js";
import { onLibraryChange } from "../stores/live.js";
import { toast } from "../stores/toast.js";
import { formatDuration, compactNumber, formatDateTime } from "../lib/format.js";

const data = ref(null);
const error = ref("");
const showHidden = ref(false);
const person = ref("");          // the chip picked: "p:<performer>" / "r:<rule id>" (4.3.0); "" = everything
const showWatch = ref(false);    // 4.3.0: the "What I watch" editor
const open = ref(null);          // the video whose details are open
const busy = ref("");
const router = useRouter();

let scanTimer = null;
async function load() {
  clearTimeout(scanTimer);
  try {
    data.value = await api(`/api/radar${showHidden.value ? "?hidden=1" : ""}`);
    error.value = "";
    if (open.value) open.value = data.value.videos.find((v) => v.id === open.value.id) || open.value;
  } catch (err) { error.value = err.message || t("Could not load the Radar"); }
  if (scanning.value.length) scanTimer = setTimeout(load, 3000);   // until the look ends
}
onMounted(load);
onBeforeUnmount(() => clearTimeout(scanTimer));
watch(showHidden, load);
// 4.2.0: the looks running now -- the scope sweeps only then
const scanning = computed(() => [...(data.value?.scanning || []), ...(data.value?.job?.running && !(data.value?.scanning || []).some((l) => l.what === "all") ? [{ what: "all" }] : [])]);
const scanText = computed(() => scanning.value.map((l) => (l.what === "all" ? t("Looking for new videos…") : t("Looking for {name}…", { name: l.name }))).join(" · "));
// the Radar changed, or one of its videos in the library (being added -> downloaded)
const stopLive = onLibraryChange((changed) => {
  if (!changed || changed.includes("radar") || (data.value?.videos || []).some((v) => changed.includes(v.id))) load();
});
onBeforeUnmount(stopLive);

const text = (a) => (a || "").toString();
const SORTS = {
  newest: (a, b) => (b.uploaded_ts || 0) - (a.uploaded_ts || 0),
  oldest: (a, b) => (a.uploaded_ts || 0) - (b.uploaded_ts || 0),
  found: (a, b) => (b.found_at || 0) - (a.found_at || 0),
  views: (a, b) => (b.views || 0) - (a.views || 0),
  likes: (a, b) => (b.likes || 0) - (a.likes || 0),
  rating: (a, b) => (b.rating || 0) - (a.rating || 0),
  longest: (a, b) => (b.seconds || 0) - (a.seconds || 0),
  shortest: (a, b) => (a.seconds || 1e9) - (b.seconds || 1e9),
  title: (a, b) => text(a.title).localeCompare(text(b.title), locale(), { sensitivity: "base" }),
  uploader: (a, b) => text(a.uploader).localeCompare(text(b.uploader), locale(), { sensitivity: "base" }) || SORTS.newest(a, b),
};
const SORT_LABELS = { newest: t("Newest first"), oldest: t("Oldest first"), found: t("Found most recently"), views: t("Most viewed"),
  likes: t("Most liked"), rating: t("Best rated"), longest: t("Longest first"), shortest: t("Shortest first"), title: t("Title A–Z"),
  uploader: t("Uploader A–Z") };
const setSort = (key) => savePref("radarSort", key);

// 4.2.0: filters (this page only; cleared on reload)
const showFilters = ref(false);
const EMPTY = () => ({ q: "", uploaders: [], tags: [], minMin: "", maxMin: "", quality: 0, within: 0, state: "", named: false, minRating: 0, reason: "" });
const f = ref(EMPTY());
const QUALITY = [[0, t("Any quality")], [720, "720p+"], [1080, "1080p+"], [1440, "1440p+"], [2160, "2160p (4K)"]];
const STATES = [["", t("Any")], ["new", t("New (last 24 hours)")], ["out", t("Not in your library")], ["in", t("In your library")]];
const REASONS = { duplicate: t("Duplicate"), not_pmv: t("Not a PMV"), not_interested: t("Not interested") };
const reasonText = (r) => REASONS[r] || r || t("No reason");
const uploaders = computed(() => [...new Set((data.value?.videos || []).map((v) => v.uploader).filter(Boolean))].sort((a, b) => a.localeCompare(b, locale(), { sensitivity: "base" })));
const tagOptions = computed(() => [...new Set((data.value?.videos || []).flatMap((v) => v.tags || []))].sort((a, b) => a.localeCompare(b, locale(), { sensitivity: "base" })));
const reasonOptions = computed(() => [...new Set((data.value?.videos || []).filter((v) => v.hidden).map((v) => v.hidden_reason || ""))]);
const activeFilters = computed(() => {
  const x = f.value;
  return [x.q.trim(), x.uploaders.length, x.tags.length, x.minMin !== "", x.maxMin !== "", x.quality, x.within, x.state, x.named, x.minRating, showHidden.value && x.reason]
    .filter(Boolean).length;
});
function clearFilters() { f.value = EMPTY(); }
const fold = (s) => text(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
function passes(v) {
  const x = f.value;
  if (person.value && !(v.watch || v.people.map((p) => `p:${p}`)).includes(person.value)) return false;
  if (x.q.trim()) {
    const hay = fold([v.title, v.uploader, v.description, ...(v.tags || []), ...(v.stars || []), ...(v.people || []), ...(v.music || [])].join(" "));
    if (!fold(x.q).split(/\s+/).filter(Boolean).every((w) => hay.includes(w))) return false;
  }
  if (x.uploaders.length && !x.uploaders.includes(v.uploader)) return false;
  if (x.tags.length && !x.tags.some((g) => (v.tags || []).includes(g))) return false;
  if (x.minMin !== "" && (v.seconds || 0) < Number(x.minMin) * 60) return false;
  if (x.maxMin !== "" && (v.seconds || 0) > Number(x.maxMin) * 60) return false;
  if (x.quality && Math.min(v.width || 0, v.height || 0) < x.quality * 0.95) return false;
  if (x.within && (!v.uploaded_ts || Date.now() / 1000 - v.uploaded_ts > x.within * 86400)) return false;
  if (x.state === "new" && !(fresh(v) && !v.in_library)) return false;
  if (x.state === "out" && v.in_library) return false;
  if (x.state === "in" && !v.in_library) return false;
  if (x.named && !v.named?.length) return false;
  if (x.minRating && (v.rating ?? -1) < x.minRating) return false;
  if (showHidden.value && x.reason && (!v.hidden || (x.reason === "-" ? v.hidden_reason : v.hidden_reason !== x.reason))) return false;
  return true;
}
const videos = computed(() => (data.value?.videos || []).filter(passes).sort(SORTS[session.prefs.radarSort] || SORTS.newest));
const view = computed(() => session.prefs.radarView);
const quality = (v) => (v.height && v.width ? `${Math.min(v.width, v.height)}p` : "");

const rel = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" });
function ago(ts) {
  if (!ts) return "";
  const s = (ts * 1000 - Date.now()) / 1000;
  const units = [["day", 86400], ["hour", 3600], ["minute", 60]];
  for (const [u, n] of units) if (Math.abs(s) >= n) return rel.format(Math.round(s / n), u);
  return rel.format(0, "minute");
}
const fresh = (v) => v.found_at && Date.now() / 1000 - v.found_at < 86400;

async function hide(v, on = true, reason = null) {
  try {
    await api(`/api/radar/${encodeURIComponent(v.id)}/hide`, { method: "POST", body: { on, reason } });
    v.hidden = on;
    v.hidden_reason = on ? reason || "" : "";
    if (on) toast(t("Hidden: {title}", { title: v.title }), { type: "info" });
    if (on && !showHidden.value && open.value?.id === v.id) open.value = null;
    load();
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
}
async function add(v) {
  busy.value = v.id;
  try {
    const r = await api(`/api/radar/${encodeURIComponent(v.id)}/add`, { method: "POST" });
    toast(r.outcome === "exists" ? t("It's already in your library") : t("Added — it's downloading (see Tasks)"), { type: "success" });
    v.in_library = true;
    v.library_state = r.outcome === "exists" ? v.library_state : "adding";
    load();
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}
const canAdd = computed(() => hasPermission("videos.add"));
// a downloaded one opens in the library; the rest (also while being added) in the Radar's sheet
function pick(v) {
  if (v.in_library && v.library_state === "done") router.push({ name: "video", params: { id: v.library_id || v.id } });
  else open.value = v;
}
// PMVHaven's names differ in case ("Ellie nova"): a favourite either way. 4.3.0: ♥ only for favourites;
// a performer watched through a rule gets ◎
const sameName = (a, b) => a.localeCompare(b, undefined, { sensitivity: "accent" }) === 0;
const isFav = (v, s) => (v.favs || v.people).some((p) => sameName(p, s));
const isWatched = (v, s) => v.people.some((p) => sameName(p, s));
const mark = (v, p) => (isFav(v, p) ? "♥" : "◎");
// the chips: what's watched (4.3.0), with the performer of a chip for "Look for … now"
const chips = computed(() => data.value?.watched || (data.value?.people || []).map((p) => ({ key: `p:${p.name}`, label: p.name, performer: p.name, count: p.count })));
const chipPerformer = computed(() => chips.value.find((c) => c.key === person.value)?.performer || "");
// 4.4.0: the rules a video matched, each with its colour (4.3 data: its labels only)
const ruleChips = (v) => v.rules || (v.why || []).map((label) => ({ id: label, label, color: "" }));
const ruleStyle = (color) => ({ "--rc": ruleColor(color) });

async function lookFor(name) {
  busy.value = "person";
  try {
    const r = await api("/api/radar/performer", { method: "POST", body: { name } });
    toast(r.new ? t("Found {n} new videos of {name}", { n: r.new, name }) : t("Nothing new of {name} in the last {days} days", { name, days: data.value.settings.days }),
      { type: r.new ? "success" : "info" });
    await load();
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}

async function lookNow() {
  busy.value = "run";
  try {
    await api("/api/radar/run", { method: "POST" });
    toast(t("Looking for new videos — this page fills in when it's done (see Tasks)"), { type: "success" });
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}

// 4.2.0: right-click (or ⋯, or the menu key) on a video: what to do with it
const menu = ref(null);   // { v, x, y, other: bool }
const menuEl = ref(null);
const otherReason = ref("");
function openMenu(v, e) {
  const r = e?.currentTarget?.getBoundingClientRect?.();
  const x = e?.type === "contextmenu" ? e.clientX : r ? r.right - 8 : 100;
  const y = e?.type === "contextmenu" ? e.clientY : r ? r.top + 8 : 100;
  menu.value = { v, x, y, other: false };
  otherReason.value = "";
  nextTick(fitMenu);
}
// kept inside the window: opens up / to the left when there's no room below / to the right
function fitMenu() {
  const el = menuEl.value;
  if (!el || !menu.value) return;
  const { width, height } = el.getBoundingClientRect();
  const m = menu.value;
  if (m.x + width > window.innerWidth - 8) m.x = Math.max(8, m.x - width);
  if (m.y + height > window.innerHeight - 8) m.y = Math.max(8, Math.min(m.y - height, window.innerHeight - height - 8));
}
const closeMenu = () => { menu.value = null; };
async function menuDo(what, arg) {
  const v = menu.value?.v;
  if (!v) return;
  if (what === "other") { menu.value.other = true; nextTick(fitMenu); return; }
  closeMenu();
  if (what === "view") pick(v);
  else if (what === "add") add(v);
  else if (what === "hide") hide(v, true, arg);
  else if (what === "show") hide(v, false);
  else if (what === "copy") {
    try { await navigator.clipboard.writeText(v.page); toast(t("Link copied"), { type: "success" }); }
    catch { toast(t("Couldn't copy the link"), { type: "error" }); }
  }
}
function onMenuKey(v, e) { if (e.key === "ContextMenu" || (e.shiftKey && e.key === "F10")) { e.preventDefault(); openMenu(v, e); } }

// hover clips (PMVHaven's previews)
const hovered = ref("");
let hoverTimer = null;
function enter(v) { if (!session.prefs.radarHover || !v.preview) return; clearTimeout(hoverTimer); hoverTimer = setTimeout(() => { hovered.value = v.id; }, 250); }
function leave() { clearTimeout(hoverTimer); hovered.value = ""; }

function onKey(e) { if (e.key === "Escape") { if (menu.value) closeMenu(); else if (open.value) open.value = null; } }
onMounted(() => document.addEventListener("keydown", onKey));
onBeforeUnmount(() => document.removeEventListener("keydown", onKey));
const startQuality = computed(() => data.value?.settings?.start_quality || "auto");
const shape = (v) => (v.height && v.width && v.height > v.width ? "portrait" : "");
</script>

<template>
  <div class="radar radar-theme" :data-theme="session.prefs.radarTheme">
    <header class="hero">
      <!-- 4.2.0: it sweeps only while a look runs -->
      <div class="scope" :class="{ idle: !scanning.length }" aria-hidden="true">
        <svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="46" /><circle cx="50" cy="50" r="31" /><circle cx="50" cy="50" r="16" />
          <path d="M50 4v92M4 50h92" /></svg>
        <template v-if="scanning.length">
          <div class="sweep" />
          <span class="blip b1" /><span class="blip b2" /><span class="blip b3" />
        </template>
      </div>
      <div class="intro">
        <h1>{{ $t("Radar") }}</h1>
        <p>{{ $t("New on PMVHaven with your favourite performers and what else you watch — the last {n} days. These aren't in your library: they play straight from PMVHaven.", { n: data?.settings?.days || 7 }) }}</p>
        <p v-if="data?.job" class="when">
          <span v-if="scanning.length" class="live"><span class="dot" />{{ scanText }}</span>
          <template v-else>
            <span v-if="data.job.last_run_at">{{ $t("Last looked {when}", { when: ago(data.job.last_run_at) }) }}</span>
            <span v-if="data.job.enabled && data.job.next_run_at">{{ data.job.last_run_at ? " · " : "" }}{{ $t("next {when}", { when: formatDateTime(data.job.next_run_at) }) }}</span>
            <span v-if="!data.job.enabled">{{ data.job.last_run_at ? " · " : "" }}{{ $t("the daily look is switched off in the Scheduler") }}</span>
          </template>
        </p>
        <!-- 4.0.1: what the last look read and found -->
        <p v-if="!data?.job && scanning.length" class="when"><span class="live"><span class="dot" />{{ scanText }}</span></p>
        <p v-if="data?.last && !scanning.length" class="when lastlook">
          {{ $t("Read {read} uploads back to {date} · {found} found", { read: formatNumber(data.last.read || 0), date: data.last.back_to ? formatDateTime(data.last.back_to) : "—", found: formatNumber(data.last.found || 0) }) }}
          <span v-if="data.last.limited" class="warn"> · {{ $t("stopped at the page limit (Server Settings → Radar)") }}</span>
          <span v-if="data.last.errors" class="warn"> · {{ $t("PMVHaven didn't answer every request — see the log") }}</span>
        </p>
      </div>
      <div class="hero-acts">
        <button class="rbtn ghost" :aria-expanded="showWatch" @click="showWatch = !showWatch">
          <Icon name="settings" :size="16" />{{ $t("What I watch") }}</button>
        <button v-if="hasPermission('settings.manage')" class="rbtn" :disabled="busy === 'run' || data?.job?.running" @click="lookNow">
          <Icon name="radar" :size="16" />{{ $t("Look now") }}</button>
      </div>
    </header>

    <RadarWatch v-if="showWatch && data?.settings?.enabled" @close="showWatch = false" @saved="load" />
    <p v-if="error" class="rerror">{{ error }}</p>
    <div v-else-if="!data" class="rgrid"><div v-for="n in 6" :key="n" class="rskel" /></div>
    <div v-else-if="!data.settings.enabled" class="rempty">
      <div class="big">📡</div><p>{{ $t("The Radar is switched off.") }}<template v-if="hasPermission('settings.manage')"> {{ $t("Turn it on in Server Settings → Radar.") }}</template></p>
    </div>
    <div v-else-if="!(data.watching ?? data.favourites)" class="rempty">
      <div class="big">♥</div>
      <p>{{ $t("Pick your favourite performers first: open a performer and press ♥ Add to favourites. Their new PMVHaven videos show up here after the next look.") }}</p>
      <p>{{ $t("Or watch other performers, tags, uploaders or creators: What I watch.") }}</p>
      <div class="racts">
        <router-link to="/performers" class="rbtn">{{ $t("Go to Performers") }}</router-link>
        <button v-if="!showWatch" class="rbtn ghost" @click="showWatch = true">{{ $t("What I watch") }}</button>
      </div>
    </div>
    <template v-else>
      <div class="rtools">
        <div class="people" role="group" :aria-label="$t('What I watch')">
          <button class="pchip" :class="{ on: !person }" @click="person = ''">{{ $t("Everything") }} <span>{{ formatNumber(data.videos.length) }}</span></button>
          <button v-for="c in chips" :key="c.key" class="pchip" :class="{ on: person === c.key, rule: c.rule || !c.performer, zero: !c.count }"
                  :style="c.rule ? ruleStyle(c.color) : undefined" dir="auto" :title="c.rule ? $t('Rule') : undefined" @click="person = person === c.key ? '' : c.key">
            <template v-if="c.rule">◆ </template>{{ c.label }} <span>{{ formatNumber(c.count) }}</span></button>
          <!-- 4.1.0: PMVHaven's videos of this performer now, through its performer filter -->
          <button v-if="chipPerformer" class="pchip look" :disabled="busy === 'person'" @click="lookFor(chipPerformer)">
            <Icon name="radar" :size="14" />{{ busy === "person" ? $t("Looking…") : $t("Look for {name} now", { name: chipPerformer }) }}</button>
        </div>
        <div class="right">
          <input v-model="f.q" class="rinput" type="search" :placeholder="$t('Search the Radar…')" :aria-label="$t('Search the Radar')">
          <button class="rtoggle" :class="{ on: showFilters || activeFilters }" :aria-expanded="showFilters" @click="showFilters = !showFilters">
            <Icon name="filter" :size="15" />{{ $t("Filters") }}<span v-if="activeFilters" class="n">{{ activeFilters }}</span></button>
          <select class="rselect" :value="session.prefs.radarSort" :aria-label="$t('Sorted by')" @change="setSort($event.target.value)">
            <option v-for="k in RADAR_SORTS" :key="k" :value="k">{{ SORT_LABELS[k] }}</option>
          </select>
          <div class="rseg" role="group" :aria-label="$t('View')">
            <button :class="{ on: view === 'grid' }" :aria-pressed="view === 'grid'" :title="$t('Cards')" :aria-label="$t('Cards')" @click="savePref('radarView', 'grid')"><Icon name="grid" :size="15" /></button>
            <button :class="{ on: view === 'table' }" :aria-pressed="view === 'table'" :title="$t('Table')" :aria-label="$t('Table')" @click="savePref('radarView', 'table')"><Icon name="table" :size="15" /></button>
          </div>
          <label class="rswitch"><input v-model="showHidden" type="checkbox">{{ $t("Show hidden") }}<span v-if="data.hidden" class="n">{{ data.hidden }}</span></label>
        </div>
      </div>

      <!-- 4.2.0: filters -->
      <section v-if="showFilters" class="rfilters" :aria-label="$t('Filters')">
        <div class="rf"><span>{{ $t("Uploaders") }}</span>
          <MultiSelect :options="uploaders" :model-value="f.uploaders" :placeholder="$t('Any uploader…')" @update:model-value="f.uploaders = $event" /></div>
        <div class="rf"><span>{{ $t("Tags") }}</span>
          <MultiSelect :options="tagOptions" :model-value="f.tags" :placeholder="$t('Any tag…')" @update:model-value="f.tags = $event" /></div>
        <div class="rf"><span>{{ $t("Length (minutes)") }}</span>
          <span class="range"><input v-model="f.minMin" class="rinput" type="number" min="0" :placeholder="$t('Min')" :aria-label="$t('Shortest, in minutes')">
            {{ $t("to") }} <input v-model="f.maxMin" class="rinput" type="number" min="0" :placeholder="$t('Max')" :aria-label="$t('Longest, in minutes')"></span></div>
        <label class="rf"><span>{{ $t("Quality") }}</span>
          <select v-model.number="f.quality" class="rselect"><option v-for="[k, l] in QUALITY" :key="k" :value="k">{{ l }}</option></select></label>
        <label class="rf"><span>{{ $t("Uploaded") }}</span>
          <select v-model.number="f.within" class="rselect">
            <option :value="0">{{ $t("Any time in the Radar's days") }}</option>
            <option v-for="n in [1, 2, 3, 5]" :key="n" :value="n">{{ $tn("In the last day", "In the last {n} days", n) }}</option>
          </select></label>
        <label class="rf"><span>{{ $t("Show") }}</span>
          <select v-model="f.state" class="rselect"><option v-for="[k, l] in STATES" :key="k" :value="k">{{ l }}</option></select></label>
        <label class="rf"><span>{{ $t("Minimum rating") }}</span>
          <select v-model.number="f.minRating" class="rselect">
            <option :value="0">{{ $t("Any rating") }}</option>
            <option v-for="r in [50, 70, 80, 90]" :key="r" :value="r">{{ $t("{percent}% or higher", { percent: r }) }}</option>
          </select></label>
        <label v-if="showHidden" class="rf"><span>{{ $t("Hidden because") }}</span>
          <select v-model="f.reason" class="rselect">
            <option value="">{{ $t("Any reason") }}</option>
            <option v-for="r in reasonOptions" :key="r || '-'" :value="r || '-'">{{ reasonText(r) }}</option>
          </select></label>
        <label class="rswitch rf-wide"><input v-model="f.named" type="checkbox">{{ $t("Only those with a performer you watch named in the title or description") }}</label>
        <div class="rf-foot">
          <span>{{ $tn("{n} video", "{n} videos", videos.length, { n: formatNumber(videos.length) }) }}</span>
          <button class="rbtn ghost" :disabled="!activeFilters" @click="clearFilters">{{ $t("Clear filters") }}</button>
        </div>
      </section>

      <div v-if="!videos.length && !data.last && !data.job?.running" class="rempty">
        <div class="big">📡</div>
        <p>{{ $t("The Radar hasn't looked yet. It looks once a day (Management → Scheduler).") }}</p>
        <button v-if="hasPermission('settings.manage')" class="rbtn" :disabled="busy === 'run'" @click="lookNow"><Icon name="radar" :size="16" />{{ $t("Look now") }}</button>
      </div>
      <div v-else-if="!videos.length && (activeFilters || person)" class="rempty">
        <div class="big">🔎</div><p>{{ $t("No video matches these filters.") }}</p>
        <button class="rbtn ghost" @click="clearFilters(); person = ''">{{ $t("Clear filters") }}</button>
      </div>
      <div v-else-if="!videos.length" class="rempty">
        <div class="big">🛰️</div><p>{{ $t("Nothing new in the last {n} days. The Radar looks again once a day.", { n: data.settings.days }) }}</p>
      </div>
      <!-- 4.2.0: the table -->
      <div v-else-if="view === 'table'" class="rtable-wrap">
        <table class="rtable">
          <thead><tr>
            <th />
            <th><button class="th" :class="{ on: session.prefs.radarSort === 'title' }" @click="setSort('title')">{{ $t("Title") }}</button></th>
            <th>{{ $t("Found for") }}</th>
            <th><button class="th" :class="{ on: session.prefs.radarSort === 'uploader' }" @click="setSort('uploader')">{{ $t("Uploader") }}</button></th>
            <th><button class="th" :class="{ on: ['newest', 'oldest'].includes(session.prefs.radarSort) }" @click="setSort(session.prefs.radarSort === 'newest' ? 'oldest' : 'newest')">{{ $t("Uploaded") }}</button></th>
            <th class="num"><button class="th" :class="{ on: ['longest', 'shortest'].includes(session.prefs.radarSort) }" @click="setSort(session.prefs.radarSort === 'longest' ? 'shortest' : 'longest')">{{ $t("Length") }}</button></th>
            <th>{{ $t("Quality") }}</th>
            <th class="num"><button class="th" :class="{ on: session.prefs.radarSort === 'views' }" @click="setSort('views')">{{ $t("Views") }}</button></th>
            <th class="num"><button class="th" :class="{ on: session.prefs.radarSort === 'likes' }" @click="setSort('likes')">{{ $t("Likes") }}</button></th>
            <th class="num"><button class="th" :class="{ on: session.prefs.radarSort === 'rating' }" @click="setSort('rating')">{{ $t("Rating") }}</button></th>
            <th />
          </tr></thead>
          <tbody>
            <tr v-for="v in videos" :key="v.id" :class="{ hidden: v.hidden, owned: v.in_library && v.library_state === 'done' }" tabindex="0"
                @click="pick(v)" @keydown.enter.self="pick(v)" @keydown="onMenuKey(v, $event)" @contextmenu.prevent="openMenu(v, $event)">
              <td class="tthumb"><img v-if="v.thumbnail" :src="v.thumbnail" alt="" loading="lazy" referrerpolicy="no-referrer"></td>
              <td class="ttitle"><span dir="auto">{{ v.title }}</span>
                <span v-if="fresh(v) && !v.in_library" class="ribbon-s">{{ $t("NEW") }}</span>
                <span v-if="v.hidden" class="hid">{{ $t("Hidden") }} · {{ reasonText(v.hidden_reason) }}</span></td>
              <td><span v-for="p in v.people" :key="p" class="star" :class="{ named: v.named?.includes(p) }">{{ mark(v, p) }} {{ p }}</span>
                <span v-for="w in ruleChips(v)" :key="w.id" class="star why" :style="ruleStyle(w.color)" dir="auto">◆ {{ w.label }}</span></td>
              <td dir="auto">{{ v.uploader }}</td>
              <td class="nowrap" :title="formatDateTime(v.uploaded_ts)">{{ ago(v.uploaded_ts) }}</td>
              <td class="num">{{ v.seconds ? formatDuration(v.seconds) : "" }}</td>
              <td>{{ quality(v) }}</td>
              <td class="num">{{ v.views != null ? compactNumber(v.views) : "" }}</td>
              <td class="num">{{ v.likes != null ? compactNumber(v.likes) : "" }}</td>
              <td class="num">{{ v.rating != null ? `${Math.round(v.rating)} %` : "" }}</td>
              <td class="tacts">
                <span v-if="v.in_library" class="lib-s">{{ v.library_state === "adding" ? $t("Adding…") : $t("In your library") }}</span>
                <button v-else-if="canAdd" class="radd-s" :disabled="busy === v.id" :title="$t('Add to library')" :aria-label="$t('Add to library')" @click.stop="add(v)"><Icon name="download" :size="15" /></button>
                <button class="rmore" :title="$t('More')" :aria-label="$t('More')" @click.stop="openMenu(v, $event)"><Icon name="more" :size="15" /></button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <!-- 4.2.1: a plain grid -- animating every card in and out on each filter / sort change was heavy -->
      <div v-else class="rgrid">
        <article v-for="v in videos" :key="v.id" class="rcard"
                 :class="{ hidden: v.hidden, owned: v.in_library && v.library_state === 'done' }" tabindex="0"
                 :title="v.in_library && v.library_state === 'done' ? $t('In your library — click to open it there') : undefined"
                 @click="pick(v)" @keydown.enter.self="pick(v)" @keydown="onMenuKey(v, $event)" @mouseenter="enter(v)" @mouseleave="leave"
                 @contextmenu.prevent="openMenu(v, $event)">
          <div class="thumb" :class="shape(v)">
            <img v-if="v.thumbnail" :src="v.thumbnail" alt="" loading="lazy" referrerpolicy="no-referrer">
            <video v-if="hovered === v.id && v.preview" :src="v.preview" autoplay muted loop playsinline />
            <span v-if="fresh(v) && !v.in_library" class="ribbon">{{ $t("NEW") }}</span>
            <span v-if="v.seconds" class="dur">{{ formatDuration(v.seconds) }}</span>
            <span v-if="v.hidden" class="hid-c">{{ $t("Hidden") }} · {{ reasonText(v.hidden_reason) }}</span>
            <button class="rmore on-card" :title="$t('More')" :aria-label="$t('More')" @click.stop="openMenu(v, $event)" @keydown.enter.stop><Icon name="more" :size="15" /></button>
            <span v-if="v.in_library" class="lib">{{ v.library_state === "adding" ? $t("Adding to your library…") : $t("In your library") }}</span>
            <!-- straight into the library, without opening it -->
            <button v-else-if="canAdd" class="radd" :disabled="busy === v.id" :aria-label="$t('Add to library')"
                    :title="$t('Add to library')" @click.stop="add(v)" @keydown.enter.stop>
              <Icon name="download" :size="16" /><span>{{ $t("Add") }}</span></button>
          </div>
          <div class="meta">
            <h3 :title="v.title" dir="auto">{{ v.title }}</h3>
            <div class="stars"><span v-for="p in v.people" :key="p" class="star" :class="{ named: v.named?.includes(p) }"
              :title="v.named?.includes(p) ? $t('Named in the title or description, not in its performer list') : undefined">{{ mark(v, p) }} {{ p }}<template v-if="v.named?.includes(p)"> · {{ $t("in the title") }}</template></span>
              <span v-for="w in ruleChips(v)" :key="w.id" class="star why" :style="ruleStyle(w.color)" dir="auto" :title="$t('Matched your rule')">◆ {{ w.label }}</span></div>
            <div class="sub">
              <span dir="auto">{{ v.uploader }}</span>
              <span>· {{ ago(v.uploaded_ts) }}</span>
              <span v-if="v.views != null">· {{ $tn("{n} view", "{n} views", v.views, { n: compactNumber(v.views) }) }}</span>
            </div>
          </div>
        </article>
      </div>
    </template>

    <!-- 4.2.0: the menu (right-click, ⋯ or the menu key) -->
    <Teleport to="body">
      <div v-if="menu" class="radar-theme rmenu-wrap" :data-theme="session.prefs.radarTheme" @mousedown.self="closeMenu" @contextmenu.prevent.self="closeMenu">
        <div ref="menuEl" class="rmenu" role="menu" :style="{ left: `${menu.x}px`, top: `${menu.y}px` }" :aria-label="menu.v.title">
          <template v-if="!menu.other">
            <button role="menuitem" @click="menuDo('view')"><Icon name="play" :size="15" />{{ menu.v.in_library && menu.v.library_state === "done" ? $t("Open in your library") : $t("View") }}</button>
            <button v-if="canAdd && !menu.v.in_library" role="menuitem" @click="menuDo('add')"><Icon name="download" :size="15" />{{ $t("Add to library") }}</button>
            <template v-if="!menu.v.hidden">
              <div class="msep">{{ $t("Hide it, because…") }}</div>
              <button v-for="(label, key) in REASONS" :key="key" role="menuitem" @click="menuDo('hide', key)">{{ label }}</button>
              <button role="menuitem" @click="menuDo('other')">{{ $t("Another reason…") }}</button>
              <button role="menuitem" class="dim" @click="menuDo('hide', null)">{{ $t("Just hide it") }}</button>
            </template>
            <button v-else role="menuitem" @click="menuDo('show')">{{ $t("Show again") }} <span class="dim">· {{ reasonText(menu.v.hidden_reason) }}</span></button>
            <div class="msep" />
            <a role="menuitem" :href="menu.v.page" target="_blank" rel="noopener noreferrer" @click="closeMenu"><Icon name="external" :size="15" />{{ $t("Open on PMVHaven") }}</a>
            <button role="menuitem" @click="menuDo('copy')"><Icon name="copy" :size="15" />{{ $t("Copy link") }}</button>
          </template>
          <form v-else class="mother" @submit.prevent="otherReason.trim() && menuDo('hide', otherReason.trim())">
            <label>{{ $t("Why hide it?") }}<input v-model="otherReason" class="rinput" maxlength="100" autofocus :placeholder="$t('e.g. wrong performer')"></label>
            <button class="rbtn" type="submit" :disabled="!otherReason.trim()">{{ $t("Hide") }}</button>
          </form>
        </div>
      </div>
    </Teleport>

    <!-- details -->
    <Teleport to="body">
      <div v-if="open" class="radar-theme rsheet-wrap" :data-theme="session.prefs.radarTheme" @mousedown.self="open = null">
        <div class="rsheet" role="dialog" aria-modal="true" :aria-label="open.title">
          <button class="rclose" :aria-label="$t('Close')" @click="open = null"><Icon name="x" /></button>
          <RadarPlayer :video="open" :autoplay="session.prefs.radarPlayOnOpen" :start-quality="startQuality" :play-via="data?.settings?.play_via || 'auto'" />
          <div class="rdetails">
            <div class="rhead">
              <div>
                <span class="badge-site">PMVHaven</span>
                <h2 dir="auto">{{ open.title }}</h2>
                <p class="sub">
                  <span dir="auto">{{ open.uploader }}</span>
                  <template v-if="open.creators?.length && open.creators.join() !== open.uploader"> · {{ $t("made by {names}", { names: open.creators.join(", ") }) }}</template>
                  · {{ formatDateTime(open.uploaded_ts) }}
                </p>
              </div>
              <div class="racts">
                <button v-if="hasPermission('videos.add') && !open.in_library" class="rbtn" :disabled="busy === open.id" @click="add(open)">
                  <Icon name="download" :size="16" />{{ $t("Add to library") }}</button>
                <span v-else-if="open.in_library && open.library_state === 'adding'" class="lib-pill">{{ $t("Adding to your library…") }}</span>
                <router-link v-else-if="open.in_library" class="rbtn" :to="{ name: 'video', params: { id: open.library_id || open.id } }">
                  {{ $t("Open in your library") }}</router-link>
                <a class="rbtn ghost" :href="open.page" target="_blank" rel="noopener noreferrer"><Icon name="external" :size="16" />{{ $t("Open on PMVHaven") }}</a>
                <button class="rbtn ghost" @click="hide(open, !open.hidden)">{{ open.hidden ? $t("Show again") : $t("Hide") }}</button>
              </div>
            </div>
            <dl class="facts">
              <div v-if="open.seconds"><dt>{{ $t("Length") }}</dt><dd>{{ formatDuration(open.seconds) }}</dd></div>
              <div v-if="open.height"><dt>{{ $t("Quality") }}</dt><dd>{{ open.width }}×{{ open.height }}</dd></div>
              <div v-if="open.views != null"><dt>{{ $t("Views") }}</dt><dd>{{ formatNumber(open.views) }}</dd></div>
              <div v-if="open.likes != null"><dt>{{ $t("Likes") }}</dt><dd>{{ formatNumber(open.likes) }}</dd></div>
              <div v-if="open.rating != null"><dt>{{ $t("Rating") }}</dt><dd>{{ Math.round(open.rating) }} %</dd></div>
              <div v-if="open.seizure"><dt>{{ $t("Warning") }}</dt><dd>{{ $t("Flashing lights") }}</dd></div>
            </dl>
            <section v-if="open.stars?.length"><h4>{{ $t("Performers") }}</h4>
              <div class="chips"><span v-for="s in open.stars" :key="s" class="rchip" :class="{ fav: isWatched(open, s) }" dir="auto">{{ isWatched(open, s) ? `${mark(open, s)} ` : "" }}{{ s }}</span></div></section>
            <section v-if="open.why?.length"><h4>{{ $t("Matched your rules") }}</h4>
              <div class="chips"><span v-for="w in ruleChips(open)" :key="w.id" class="rchip rule" :style="ruleStyle(w.color)" dir="auto">◆ {{ w.label }}</span></div></section>
            <section v-if="open.named?.length"><h4>{{ $t("Named in the title or description") }}</h4>
              <div class="chips"><span v-for="s in open.named" :key="s" class="rchip fav" dir="auto">{{ mark(open, s) }} {{ s }}</span></div>
              <p class="note">{{ $t("PMVHaven doesn't list them as performers of this video.") }}</p></section>
            <section v-if="open.tags?.length"><h4>{{ $t("Tags") }}</h4>
              <div class="chips"><span v-for="g in open.tags" :key="g" class="rchip" dir="auto">{{ g }}</span></div></section>
            <section v-if="open.music?.length"><h4>{{ $t("Music") }}</h4>
              <div class="chips"><span v-for="m in open.music" :key="m" class="rchip" dir="auto">♪ {{ m }}</span></div></section>
            <section v-if="open.description"><h4>{{ $t("Description") }}</h4><p class="desc" dir="auto">{{ open.description }}</p></section>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style>
/* Radar's own colours (not scoped: the details sheet is teleported to <body>). */
.radar-theme { --r-bg: #031417; --r-bg2: #062a2e; --r-panel: #0a2326; --r-card: #0b2a2e; --r-line: rgba(45, 212, 191, 0.22);
  --r-text: #e6fffb; --r-text-dim: #8fbcb6; --r-accent: #2dd4bf; --r-accent2: #22d3ee; --r-glow: rgba(45, 212, 191, 0.35); }
.radar-theme[data-theme="violet"] { --r-bg: #0e0718; --r-bg2: #1d0f33; --r-panel: #170c29; --r-card: #1a0f2e; --r-line: rgba(167, 139, 250, 0.25);
  --r-text: #f3eeff; --r-text-dim: #b4a6d6; --r-accent: #a78bfa; --r-accent2: #f472b6; --r-glow: rgba(167, 139, 250, 0.35); }
.radar-theme[data-theme="lime"] { --r-bg: #0b1203; --r-bg2: #172a06; --r-panel: #131f07; --r-card: #162608; --r-line: rgba(163, 230, 53, 0.22);
  --r-text: #f5ffe6; --r-text-dim: #a9c288; --r-accent: #a3e635; --r-accent2: #facc15; --r-glow: rgba(163, 230, 53, 0.3); }
.radar-theme[data-theme="ocean"] { --r-bg: #020b1a; --r-bg2: #06203f; --r-panel: #071a33; --r-card: #0a1e3b; --r-line: rgba(56, 189, 248, 0.25);
  --r-text: #e8f6ff; --r-text-dim: #8db2cf; --r-accent: #38bdf8; --r-accent2: #818cf8; --r-glow: rgba(56, 189, 248, 0.35); }

.radar-theme .rbtn { display: inline-flex; align-items: center; gap: 0.45rem; padding: 0.5rem 0.9rem; border-radius: 999px; border: 1px solid transparent;
  background: linear-gradient(135deg, var(--r-accent), var(--r-accent2)); color: #021013; font-weight: 700; font-size: 0.875rem; cursor: pointer; text-decoration: none; }
.radar-theme .rbtn:disabled { opacity: 0.55; cursor: default; }
.radar-theme .rbtn.ghost { background: transparent; color: var(--r-text); border-color: var(--r-line); font-weight: 600; }
.radar-theme .rbtn.ghost:hover { border-color: var(--r-accent); color: var(--r-accent); }
/* 4.2.0: the right-click menu (teleported) */
.rmenu-wrap { position: fixed; inset: 0; z-index: 120; }
.rmenu { position: fixed; min-width: 14rem; max-width: 18rem; padding: 0.35rem; border-radius: 0.8rem; border: 1px solid var(--r-line);
  background: var(--r-panel); color: var(--r-text); box-shadow: 0 1rem 2.5rem -1rem rgba(0, 0, 0, 0.7); display: flex; flex-direction: column; }
.rmenu button, .rmenu a { display: flex; align-items: center; gap: 0.55rem; width: 100%; padding: 0.45rem 0.6rem; border: 0; border-radius: 0.5rem;
  background: none; color: inherit; font: inherit; font-size: 0.875rem; text-align: start; cursor: pointer; text-decoration: none; }
.rmenu button:hover, .rmenu a:hover, .rmenu button:focus-visible, .rmenu a:focus-visible { background: color-mix(in srgb, var(--r-accent) 16%, transparent); color: var(--r-accent); outline: none; }
.rmenu .dim { color: var(--r-text-dim); }
.rmenu .msep { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--r-text-dim); padding: 0.45rem 0.6rem 0.2rem; border-top: 1px solid var(--r-line); margin-top: 0.25rem; }
.rmenu .msep:empty { padding: 0; margin: 0.25rem 0; }
.rmenu .mother { display: flex; flex-direction: column; gap: 0.5rem; padding: 0.5rem; font-size: 0.85rem; }
.rmenu .mother label { display: flex; flex-direction: column; gap: 0.35rem; }
.rmenu .rinput { background: var(--r-bg); color: var(--r-text); border: 1px solid var(--r-line); border-radius: 0.5rem; padding: 0.4rem 0.55rem; font: inherit; }
</style>

<style scoped>
/* 4.0.1: the whole window (the content area has no height of its own, so 100% did nothing) */
.radar { min-height: 100vh; min-height: 100dvh; padding: 1.25rem 1.5rem 3rem; color: var(--r-text);
  background: radial-gradient(1200px 500px at 10% -10%, var(--r-bg2), transparent 60%), radial-gradient(900px 400px at 110% 10%, color-mix(in srgb, var(--r-accent2) 14%, transparent), transparent 60%), var(--r-bg); }
.hero { display: flex; align-items: center; gap: 1.5rem; padding: 1.25rem 1.5rem; border-radius: 1.25rem; border: 1px solid var(--r-line);
  background: linear-gradient(120deg, color-mix(in srgb, var(--r-panel) 92%, transparent), color-mix(in srgb, var(--r-bg2) 70%, transparent)); margin-bottom: 1.25rem; }
.scope { position: relative; width: 6.5rem; height: 6.5rem; flex: none; border-radius: 50%; overflow: hidden;
  background: radial-gradient(circle, color-mix(in srgb, var(--r-accent) 12%, transparent), transparent 70%); }
.scope svg { position: absolute; inset: 0; fill: none; stroke: var(--r-line); stroke-width: 1; }
.sweep { position: absolute; inset: 0; border-radius: 50%; background: conic-gradient(from 0deg, transparent 0deg, transparent 290deg, color-mix(in srgb, var(--r-accent) 55%, transparent) 360deg);
  animation: sweep 3.2s linear infinite; }
.blip { position: absolute; width: 0.45rem; height: 0.45rem; border-radius: 50%; background: var(--r-accent); box-shadow: 0 0 0.6rem var(--r-accent); animation: blip 3.2s ease-out infinite; }
.b1 { left: 64%; top: 26%; } .b2 { left: 28%; top: 62%; animation-delay: 1.1s; } .b3 { left: 70%; top: 70%; animation-delay: 2.1s; }
@keyframes sweep { to { transform: rotate(360deg); } }
@keyframes blip { 0% { opacity: 0; transform: scale(0.4); } 10% { opacity: 1; transform: scale(1.2); } 60%, 100% { opacity: 0; transform: scale(1); } }
.intro { flex: 1; min-width: 0; }
.intro h1 { margin: 0 0 0.25rem; font-size: 1.75rem; letter-spacing: 0.02em; background: linear-gradient(90deg, var(--r-accent), var(--r-accent2)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.intro p { margin: 0; color: var(--r-text-dim); font-size: 0.9375rem; }
.when { margin-top: 0.4rem !important; font-size: 0.8125rem !important; }
.live { display: inline-flex; align-items: center; gap: 0.4rem; color: var(--r-accent); }
.live .dot { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--r-accent); animation: blip 1.2s infinite; }
.rtools { display: flex; align-items: flex-start; gap: 1rem; margin-bottom: 1rem; flex-wrap: wrap; }
.people { display: flex; gap: 0.4rem; flex-wrap: wrap; flex: 1; min-width: 0; }
.pchip { border: 1px solid var(--r-line); background: color-mix(in srgb, var(--r-card) 80%, transparent); color: var(--r-text); border-radius: 999px; padding: 0.3rem 0.75rem; font-size: 0.8125rem; cursor: pointer; }
.pchip span { color: var(--r-text-dim); margin-inline-start: 0.25rem; }
.pchip.on { border-color: var(--r-accent); background: color-mix(in srgb, var(--r-accent) 18%, transparent); }
.right { display: flex; align-items: center; gap: 0.75rem; }
.rselect { background: var(--r-panel); color: var(--r-text); border: 1px solid var(--r-line); border-radius: 0.6rem; padding: 0.35rem 0.6rem; font: inherit; font-size: 0.875rem; }
.rswitch { display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.875rem; color: var(--r-text-dim); }
.rswitch .n { background: var(--r-line); border-radius: 999px; padding: 0 0.4rem; font-size: 0.75rem; }
.rgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr)); gap: 1.25rem 1rem; }
.rskel { aspect-ratio: 16 / 12; border-radius: 1rem; background: linear-gradient(90deg, var(--r-card), var(--r-panel), var(--r-card)); background-size: 200% 100%; animation: sk 1.4s infinite; }
@keyframes sk { to { background-position: -200% 0; } }
/* 4.2.1: cards off screen aren't laid out or painted (content-visibility); on hover only the lift animates (on the
   GPU) -- the glow just appears, instead of a big blurred shadow being redrawn on every frame of a transition */
.rcard { border-radius: 1rem; overflow: hidden; background: var(--r-card); border: 1px solid var(--r-line); cursor: pointer; transition: transform 0.18s, border-color 0.18s; outline: none;
  content-visibility: auto; contain-intrinsic-size: auto 18rem; }
.rcard:hover, .rcard:focus-visible { transform: translateY(-3px); border-color: var(--r-accent); box-shadow: 0 0.75rem 2rem -0.75rem var(--r-glow); }
.rcard.hidden { opacity: 0.5; }
/* 4.2.0 */
.scope.idle { opacity: 0.55; }
.rinput { background: var(--r-panel); color: var(--r-text); border: 1px solid var(--r-line); border-radius: 0.6rem; padding: 0.35rem 0.6rem; font: inherit; font-size: 0.875rem; min-width: 0; }
.right .rinput[type="search"] { width: 13rem; }
.right { flex-wrap: wrap; }
.rtoggle { display: inline-flex; align-items: center; gap: 0.35rem; border: 1px solid var(--r-line); background: var(--r-panel); color: var(--r-text); border-radius: 0.6rem; padding: 0.35rem 0.7rem; font: inherit; font-size: 0.875rem; cursor: pointer; }
.rtoggle.on { border-color: var(--r-accent); color: var(--r-accent); }
.rtoggle .n, .rswitch .n { background: var(--r-line); border-radius: 999px; padding: 0 0.4rem; font-size: 0.75rem; }
.rseg { display: inline-flex; border: 1px solid var(--r-line); border-radius: 0.6rem; overflow: hidden; }
.rseg button { background: var(--r-panel); color: var(--r-text-dim); border: 0; padding: 0.35rem 0.55rem; cursor: pointer; display: grid; place-items: center; }
.rseg button.on { background: color-mix(in srgb, var(--r-accent) 22%, var(--r-panel)); color: var(--r-accent); }
.rfilters { display: grid; grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); gap: 0.75rem 1rem; padding: 1rem; margin-bottom: 1rem;
  border: 1px solid var(--r-line); border-radius: 1rem; background: color-mix(in srgb, var(--r-panel) 90%, transparent); }
.rf { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.8125rem; color: var(--r-text-dim); }
.rf .rselect, .rf .rinput { width: 100%; }
.rf .range { display: flex; align-items: center; gap: 0.4rem; }
.rf-wide { grid-column: 1 / -1; }
.rf-foot { grid-column: 1 / -1; display: flex; justify-content: space-between; align-items: center; color: var(--r-text-dim); font-size: 0.8125rem;
  border-top: 1px solid var(--r-line); padding-top: 0.6rem; }
.rfilters :deep(.input), .rfilters :deep(.ms-input) { background: var(--r-panel); color: var(--r-text); border-color: var(--r-line); }
.rmore { display: grid; place-items: center; width: 1.9rem; height: 1.9rem; border-radius: 999px; border: 1px solid var(--r-line); background: rgba(0, 0, 0, 0.6); color: var(--r-text); cursor: pointer; }
.rmore.on-card { position: absolute; bottom: 0.45rem; inset-inline-end: 3.6rem; opacity: 0; transition: opacity 0.15s; }
.rcard:hover .rmore.on-card, .rcard:focus-within .rmore.on-card { opacity: 1; }
@media (hover: none) { .rmore.on-card { opacity: 1; } }
.hid-c { position: absolute; top: 0.5rem; inset-inline-start: 0.5rem; background: rgba(0, 0, 0, 0.75); color: var(--r-text); font-size: 0.6875rem; padding: 0.1rem 0.45rem; border-radius: 0.3rem; }
.rtable-wrap { overflow-x: auto; border: 1px solid var(--r-line); border-radius: 1rem; background: color-mix(in srgb, var(--r-card) 85%, transparent); }
.rtable { width: 100%; border-collapse: collapse; font-size: 0.84rem; }
.rtable th { text-align: start; font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--r-text-dim); padding: 0.55rem 0.6rem; border-bottom: 1px solid var(--r-line); white-space: nowrap; }
.rtable td { padding: 0.4rem 0.6rem; border-bottom: 1px solid color-mix(in srgb, var(--r-line) 60%, transparent); vertical-align: middle; }
.rtable tbody tr { cursor: pointer; outline: none; }
.rtable tbody tr:hover, .rtable tbody tr:focus-visible { background: color-mix(in srgb, var(--r-accent) 9%, transparent); }
.rtable tr.hidden { opacity: 0.55; }
.rtable tr.owned { opacity: 0.6; filter: grayscale(0.7); }
.rtable .num { text-align: end; font-variant-numeric: tabular-nums; white-space: nowrap; }
.rtable .nowrap { white-space: nowrap; }
.rtable .th { background: none; border: 0; padding: 0; font: inherit; color: inherit; text-transform: inherit; letter-spacing: inherit; cursor: pointer; }
.rtable .th.on { color: var(--r-accent); }
.tthumb { width: 6.5rem; }
.tthumb img { width: 6rem; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 0.4rem; display: block; background: #000; }
.ttitle { min-width: 14rem; max-width: 26rem; }
.ttitle > span:first-child { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; font-weight: 600; }
.ribbon-s { font-size: 0.625rem; font-weight: 800; color: #021013; background: var(--r-accent); border-radius: 0.3rem; padding: 0 0.3rem; margin-inline-start: 0.3rem; }
.hid { display: block; font-size: 0.72rem; color: var(--r-text-dim); }
.rtable .star { display: inline-block; margin: 0.1rem 0.2rem 0.1rem 0; white-space: nowrap; }
.tacts { white-space: nowrap; text-align: end; }
.tacts > * { vertical-align: middle; margin-inline-start: 0.3rem; }
.tacts .rmore, .tacts .radd-s { display: inline-grid; }
.radd-s { display: inline-grid; place-items: center; width: 1.9rem; height: 1.9rem; border-radius: 999px; border: 1px solid var(--r-accent); background: transparent; color: var(--r-accent); cursor: pointer; }
.radd-s:hover { background: var(--r-accent); color: #021013; }
.lib-s { font-size: 0.72rem; color: var(--r-accent); font-weight: 700; }
/* downloaded: greyed out, opens in the library */
.rcard.owned { filter: grayscale(0.85); opacity: 0.55; }
.rcard.owned:hover, .rcard.owned:focus-visible { filter: grayscale(0.3); opacity: 0.9; }
.radd { position: absolute; top: 0.45rem; inset-inline-end: 0.45rem; display: inline-flex; align-items: center; gap: 0.3rem;
  padding: 0.3rem 0.6rem; border-radius: 999px; border: 1px solid var(--r-accent); background: rgba(0, 0, 0, 0.72); color: var(--r-accent);
  font: inherit; font-size: 0.8125rem; font-weight: 700; cursor: pointer; opacity: 0; transform: translateY(-2px); transition: opacity 0.15s, transform 0.15s, background 0.15s; }
.rcard:hover .radd, .rcard:focus-within .radd, .radd:focus-visible { opacity: 1; transform: none; }
.radd:hover { background: var(--r-accent); color: #021013; }
.radd:disabled { opacity: 0.6; cursor: progress; }
@media (hover: none) { .radd { opacity: 1; transform: none; } }
@media (max-width: 56.25rem) { .radar { min-height: calc(100dvh - 3.25rem); } }   /* under the phone bar (App.vue) */
.thumb { position: relative; aspect-ratio: 16 / 9; background: #000; }
.thumb img, .thumb video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.thumb.portrait img, .thumb.portrait video { object-fit: contain; }
.ribbon { position: absolute; top: 0.5rem; inset-inline-start: 0.5rem; background: linear-gradient(135deg, var(--r-accent), var(--r-accent2)); color: #021013; font-weight: 800; font-size: 0.6875rem; letter-spacing: 0.08em; padding: 0.15rem 0.45rem; border-radius: 0.35rem; }
.dur { position: absolute; bottom: 0.45rem; inset-inline-end: 0.45rem; background: rgba(0, 0, 0, 0.75); color: #fff; font-size: 0.75rem; padding: 0.05rem 0.35rem; border-radius: 0.3rem; font-variant-numeric: tabular-nums; }
.lib { position: absolute; bottom: 0.45rem; inset-inline-start: 0.45rem; background: rgba(0, 0, 0, 0.75); color: var(--r-accent); font-size: 0.6875rem; font-weight: 700; padding: 0.1rem 0.4rem; border-radius: 0.3rem; border: 1px solid var(--r-line); }
.meta { padding: 0.65rem 0.8rem 0.8rem; }
.meta h3 { margin: 0 0 0.35rem; font-size: 0.9375rem; line-height: 1.3; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.stars { display: flex; flex-wrap: wrap; gap: 0.3rem; margin-bottom: 0.35rem; }
.star.named { border-style: dashed; }
.star.why { color: var(--rc, var(--r-accent)); border-color: color-mix(in srgb, var(--rc, var(--r-accent)) 55%, transparent); }
/* 4.4.0: rules have their own colour (lib/radarColors.js), favourites the scheme's accent */
.pchip.rule { color: var(--rc, var(--r-text)); border-color: color-mix(in srgb, var(--rc, var(--r-line)) 55%, transparent); }
.pchip.rule.on { border-color: var(--rc, var(--r-accent)); background: color-mix(in srgb, var(--rc, var(--r-accent)) 18%, transparent); }
.pchip.zero { opacity: 0.6; }
.rchip.rule { border-color: var(--rc); color: var(--rc); }
.pchip.look { display: inline-flex; align-items: center; gap: 0.35rem; border-style: dashed; color: var(--r-accent); }
.note { margin: 0.35rem 0 0; font-size: 0.75rem; color: var(--r-text-dim); }
.star { font-size: 0.75rem; color: var(--r-accent); border: 1px solid var(--r-line); border-radius: 999px; padding: 0.05rem 0.5rem; }
.sub { color: var(--r-text-dim); font-size: 0.8125rem; display: flex; flex-wrap: wrap; gap: 0.25rem; }
.rempty { text-align: center; padding: 3rem 1rem; color: var(--r-text-dim); border: 1px dashed var(--r-line); border-radius: 1rem; display: grid; gap: 1rem; justify-items: center; }
.rempty .big { font-size: 2.5rem; }
.rerror { color: #fca5a5; }
.lastlook { margin-top: 0.15rem; }
.lastlook .warn { color: #fbbf24; }
/* details sheet */
.rsheet-wrap { position: fixed; inset: 0; z-index: 110; /* 4.2.1: no backdrop blur -- the GPU blurred the whole page again on every frame (each video frame, each animation) */
  background: color-mix(in srgb, var(--r-bg) 90%, transparent);
  display: flex; justify-content: center; align-items: flex-start; padding: 4vh 1rem; overflow-y: auto; min-height: 0; color: var(--r-text); }
.rsheet { position: relative; width: min(64rem, 100%); background: var(--r-panel); border: 1px solid var(--r-line); border-radius: 1.25rem; padding: 1rem; box-shadow: 0 2rem 5rem -2rem var(--r-glow); }
.rclose { position: absolute; top: -0.75rem; inset-inline-end: -0.75rem; z-index: 2; width: 2.25rem; height: 2.25rem; border-radius: 50%; border: 1px solid var(--r-line);
  background: var(--r-bg); color: var(--r-text); display: grid; place-items: center; cursor: pointer; }
.rdetails { padding: 1rem 0.25rem 0.25rem; }
.rhead { display: flex; gap: 1rem; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; }
.rhead h2 { margin: 0.35rem 0 0.25rem; font-size: 1.35rem; }
.badge-site { font-size: 0.6875rem; font-weight: 800; letter-spacing: 0.08em; text-transform: uppercase; color: var(--r-accent); border: 1px solid var(--r-line); border-radius: 0.35rem; padding: 0.1rem 0.45rem; }
.racts { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; }
.hero-acts { display: flex; flex-wrap: wrap; gap: 0.5rem; justify-content: flex-end; }
.rempty .racts { justify-content: center; }
.lib-pill { color: var(--r-accent); font-weight: 700; font-size: 0.875rem; }
.facts { display: grid; grid-template-columns: repeat(auto-fill, minmax(8rem, 1fr)); gap: 0.6rem; margin: 1rem 0; }
.facts div { background: var(--r-card); border: 1px solid var(--r-line); border-radius: 0.75rem; padding: 0.5rem 0.7rem; }
.facts dt { font-size: 0.75rem; color: var(--r-text-dim); }
.facts dd { margin: 0.1rem 0 0; font-weight: 700; font-variant-numeric: tabular-nums; }
.rdetails h4 { margin: 1rem 0 0.4rem; font-size: 0.8125rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--r-text-dim); }
.chips { display: flex; flex-wrap: wrap; gap: 0.35rem; }
.rchip { border: 1px solid var(--r-line); border-radius: 999px; padding: 0.15rem 0.6rem; font-size: 0.8125rem; background: var(--r-card); }
.rchip.fav { border-color: var(--r-accent); color: var(--r-accent); }
.desc { white-space: pre-wrap; color: var(--r-text-dim); margin: 0; font-size: 0.9rem; }
@media (max-width: 40rem) {
  .radar { padding: 0.75rem 0.75rem 2rem; }
  .hero { flex-direction: column; text-align: center; padding: 1rem; }
  .scope { width: 5rem; height: 5rem; }
  .rgrid { grid-template-columns: 1fr; }
  .rsheet { padding: 0.6rem; }
}
@media (prefers-reduced-motion: reduce) { .sweep, .blip, .rskel, .live .dot { animation: none; } .rcard { transition: none; } }
</style>
