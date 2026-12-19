<script setup>
// Radar (4.0.0, backend library_mixins/radar.py): new PMVHaven videos with your favourite
// performers, found by a daily Scheduler job. These are PMVHaven's videos, not yours: the page has
// its own colours (My Settings → Radar), plays straight from PMVHaven, and "Add to library"
// downloads one like any link.
import { t, locale, formatNumber } from "../lib/i18n.js";
import { ref, computed, onMounted, onBeforeUnmount, watch } from "vue";
import { useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
import RadarPlayer from "../components/radar/RadarPlayer.vue";
import { api } from "../lib/api.js";
import { session, savePref, hasPermission } from "../stores/session.js";
import { onLibraryChange } from "../stores/live.js";
import { toast } from "../stores/toast.js";
import { formatDuration, compactNumber, formatDateTime } from "../lib/format.js";

const data = ref(null);
const error = ref("");
const showHidden = ref(false);
const person = ref("");          // "" = everyone
const open = ref(null);          // the video whose details are open
const busy = ref("");
const router = useRouter();

async function load() {
  try {
    data.value = await api(`/api/radar${showHidden.value ? "?hidden=1" : ""}`);
    error.value = "";
    if (open.value) open.value = data.value.videos.find((v) => v.id === open.value.id) || open.value;
  } catch (err) { error.value = err.message || t("Could not load the Radar"); }
}
onMounted(load);
watch(showHidden, load);
// the Radar changed, or one of its videos in the library (being added -> downloaded)
const stopLive = onLibraryChange((changed) => {
  if (!changed || changed.includes("radar") || (data.value?.videos || []).some((v) => changed.includes(v.id))) load();
});
onBeforeUnmount(stopLive);

const SORTS = {
  newest: (a, b) => (b.uploaded_ts || 0) - (a.uploaded_ts || 0),
  views: (a, b) => (b.views || 0) - (a.views || 0),
  likes: (a, b) => (b.likes || 0) - (a.likes || 0),
  rating: (a, b) => (b.rating || 0) - (a.rating || 0),
  longest: (a, b) => (b.seconds || 0) - (a.seconds || 0),
};
const videos = computed(() => {
  const list = (data.value?.videos || []).filter((v) => !person.value || v.people.includes(person.value));
  return [...list].sort(SORTS[session.prefs.radarSort] || SORTS.newest);
});

const rel = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" });
function ago(ts) {
  if (!ts) return "";
  const s = (ts * 1000 - Date.now()) / 1000;
  const units = [["day", 86400], ["hour", 3600], ["minute", 60]];
  for (const [u, n] of units) if (Math.abs(s) >= n) return rel.format(Math.round(s / n), u);
  return rel.format(0, "minute");
}
const fresh = (v) => v.found_at && Date.now() / 1000 - v.found_at < 86400;

async function hide(v, on = true) {
  try {
    await api(`/api/radar/${encodeURIComponent(v.id)}/hide`, { method: "POST", body: { on } });
    v.hidden = on;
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
// PMVHaven's names differ in case ("Ellie nova"): a favourite either way
const isFav = (v, s) => v.people.some((p) => p.localeCompare(s, undefined, { sensitivity: "accent" }) === 0);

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

// hover clips (PMVHaven's previews)
const hovered = ref("");
let hoverTimer = null;
function enter(v) { if (!session.prefs.radarHover || !v.preview) return; clearTimeout(hoverTimer); hoverTimer = setTimeout(() => { hovered.value = v.id; }, 250); }
function leave() { clearTimeout(hoverTimer); hovered.value = ""; }

function onKey(e) { if (e.key === "Escape" && open.value) open.value = null; }
onMounted(() => document.addEventListener("keydown", onKey));
onBeforeUnmount(() => document.removeEventListener("keydown", onKey));
const quality = computed(() => data.value?.settings?.start_quality || "auto");
const shape = (v) => (v.height && v.width && v.height > v.width ? "portrait" : "");
</script>

<template>
  <div class="radar radar-theme" :data-theme="session.prefs.radarTheme">
    <header class="hero">
      <div class="scope" aria-hidden="true">
        <svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="46" /><circle cx="50" cy="50" r="31" /><circle cx="50" cy="50" r="16" />
          <path d="M50 4v92M4 50h92" /></svg>
        <div class="sweep" />
        <span class="blip b1" /><span class="blip b2" /><span class="blip b3" />
      </div>
      <div class="intro">
        <h1>{{ $t("Radar") }}</h1>
        <p>{{ $t("New on PMVHaven with your favourite performers — the last {n} days. These aren't in your library: they play straight from PMVHaven.", { n: data?.settings?.days || 7 }) }}</p>
        <p v-if="data?.job" class="when">
          <span v-if="data.job.running" class="live"><span class="dot" />{{ $t("Looking now…") }}</span>
          <template v-else>
            <span v-if="data.job.last_run_at">{{ $t("Last looked {when}", { when: ago(data.job.last_run_at) }) }}</span>
            <span v-if="data.job.enabled && data.job.next_run_at">{{ data.job.last_run_at ? " · " : "" }}{{ $t("next {when}", { when: formatDateTime(data.job.next_run_at) }) }}</span>
            <span v-if="!data.job.enabled">{{ data.job.last_run_at ? " · " : "" }}{{ $t("the daily look is switched off in the Scheduler") }}</span>
          </template>
        </p>
        <!-- 4.0.1: what the last look read and found -->
        <p v-if="data?.last && !data?.job?.running" class="when lastlook">
          {{ $t("Read {read} uploads back to {date} · {found} with favourites", { read: formatNumber(data.last.read || 0), date: data.last.back_to ? formatDateTime(data.last.back_to) : "—", found: formatNumber(data.last.found || 0) }) }}
          <span v-if="data.last.limited" class="warn"> · {{ $t("stopped at the page limit (Server Settings → Radar)") }}</span>
          <span v-if="data.last.errors" class="warn"> · {{ $t("PMVHaven didn't answer every request — see the log") }}</span>
        </p>
      </div>
      <div class="hero-acts">
        <button v-if="hasPermission('settings.manage')" class="rbtn" :disabled="busy === 'run' || data?.job?.running" @click="lookNow">
          <Icon name="radar" :size="16" />{{ $t("Look now") }}</button>
      </div>
    </header>

    <p v-if="error" class="rerror">{{ error }}</p>
    <div v-else-if="!data" class="rgrid"><div v-for="n in 6" :key="n" class="rskel" /></div>
    <div v-else-if="!data.settings.enabled" class="rempty">
      <div class="big">📡</div><p>{{ $t("The Radar is switched off.") }}<template v-if="hasPermission('settings.manage')"> {{ $t("Turn it on in Server Settings → Radar.") }}</template></p>
    </div>
    <div v-else-if="!data.favourites" class="rempty">
      <div class="big">♥</div>
      <p>{{ $t("Pick your favourite performers first: open a performer and press ♥ Add to favourites. Their new PMVHaven videos show up here after the next look.") }}</p>
      <router-link to="/performers" class="rbtn">{{ $t("Go to Performers") }}</router-link>
    </div>
    <template v-else>
      <div class="rtools">
        <div class="people" role="group" :aria-label="$t('Performers')">
          <button class="pchip" :class="{ on: !person }" @click="person = ''">{{ $t("Everyone") }} <span>{{ formatNumber(data.videos.length) }}</span></button>
          <button v-for="p in data.people" :key="p.name" class="pchip" :class="{ on: person === p.name }" @click="person = person === p.name ? '' : p.name">
            {{ p.name }} <span>{{ formatNumber(p.count) }}</span></button>
          <!-- 4.1.0: PMVHaven's videos of this performer now, through its performer filter -->
          <button v-if="person" class="pchip look" :disabled="busy === 'person'" @click="lookFor(person)">
            <Icon name="radar" :size="14" />{{ busy === "person" ? $t("Looking…") : $t("Look for {name} now", { name: person }) }}</button>
        </div>
        <div class="right">
          <select class="rselect" :value="session.prefs.radarSort" :aria-label="$t('Sorted by')" @change="savePref('radarSort', $event.target.value)">
            <option value="newest">{{ $t("Newest first") }}</option>
            <option value="views">{{ $t("Most viewed") }}</option>
            <option value="likes">{{ $t("Most liked") }}</option>
            <option value="rating">{{ $t("Best rated") }}</option>
            <option value="longest">{{ $t("Longest first") }}</option>
          </select>
          <label class="rswitch"><input v-model="showHidden" type="checkbox">{{ $t("Show hidden") }}<span v-if="data.hidden" class="n">{{ data.hidden }}</span></label>
        </div>
      </div>

      <div v-if="!videos.length && !data.last && !data.job?.running" class="rempty">
        <div class="big">📡</div>
        <p>{{ $t("The Radar hasn't looked yet. It looks once a day (Management → Scheduler).") }}</p>
        <button v-if="hasPermission('settings.manage')" class="rbtn" :disabled="busy === 'run'" @click="lookNow"><Icon name="radar" :size="16" />{{ $t("Look now") }}</button>
      </div>
      <div v-else-if="!videos.length" class="rempty">
        <div class="big">🛰️</div><p>{{ $t("Nothing new in the last {n} days. The Radar looks again once a day.", { n: data.settings.days }) }}</p>
      </div>
      <TransitionGroup v-else name="rfade" tag="div" class="rgrid">
        <article v-for="v in videos" :key="v.id" class="rcard"
                 :class="{ hidden: v.hidden, owned: v.in_library && v.library_state === 'done' }" tabindex="0"
                 :title="v.in_library && v.library_state === 'done' ? $t('In your library — click to open it there') : undefined"
                 @click="pick(v)" @keydown.enter.self="pick(v)" @mouseenter="enter(v)" @mouseleave="leave">
          <div class="thumb" :class="shape(v)">
            <img v-if="v.thumbnail" :src="v.thumbnail" alt="" loading="lazy" referrerpolicy="no-referrer">
            <video v-if="hovered === v.id && v.preview" :src="v.preview" autoplay muted loop playsinline />
            <span v-if="fresh(v) && !v.in_library" class="ribbon">{{ $t("NEW") }}</span>
            <span v-if="v.seconds" class="dur">{{ formatDuration(v.seconds) }}</span>
            <span v-if="v.in_library" class="lib">{{ v.library_state === "adding" ? $t("Adding to your library…") : $t("In your library") }}</span>
            <!-- straight into the library, without opening it -->
            <button v-else-if="canAdd" class="radd" :disabled="busy === v.id" :aria-label="$t('Add to library')"
                    :title="$t('Add to library')" @click.stop="add(v)" @keydown.enter.stop>
              <Icon name="download" :size="16" /><span>{{ $t("Add") }}</span></button>
          </div>
          <div class="meta">
            <h3 :title="v.title" dir="auto">{{ v.title }}</h3>
            <div class="stars"><span v-for="p in v.people" :key="p" class="star" :class="{ named: v.named?.includes(p) }"
              :title="v.named?.includes(p) ? $t('Named in the title or description, not in its performer list') : undefined">♥ {{ p }}<template v-if="v.named?.includes(p)"> · {{ $t("in the title") }}</template></span></div>
            <div class="sub">
              <span dir="auto">{{ v.uploader }}</span>
              <span>· {{ ago(v.uploaded_ts) }}</span>
              <span v-if="v.views != null">· {{ $tn("{n} view", "{n} views", v.views, { n: compactNumber(v.views) }) }}</span>
            </div>
          </div>
        </article>
      </TransitionGroup>
    </template>

    <!-- details -->
    <Teleport to="body">
      <div v-if="open" class="radar-theme rsheet-wrap" :data-theme="session.prefs.radarTheme" @mousedown.self="open = null">
        <div class="rsheet" role="dialog" aria-modal="true" :aria-label="open.title">
          <button class="rclose" :aria-label="$t('Close')" @click="open = null"><Icon name="x" /></button>
          <RadarPlayer :video="open" :autoplay="session.prefs.radarPlayOnOpen" :start-quality="quality" :play-via="data?.settings?.play_via || 'auto'" />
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
              <div class="chips"><span v-for="s in open.stars" :key="s" class="rchip" :class="{ fav: isFav(open, s) }" dir="auto">{{ isFav(open, s) ? "♥ " : "" }}{{ s }}</span></div></section>
            <section v-if="open.named?.length"><h4>{{ $t("Named in the title or description") }}</h4>
              <div class="chips"><span v-for="s in open.named" :key="s" class="rchip fav" dir="auto">♥ {{ s }}</span></div>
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
.rcard { border-radius: 1rem; overflow: hidden; background: var(--r-card); border: 1px solid var(--r-line); cursor: pointer; transition: transform 0.18s, box-shadow 0.18s, border-color 0.18s; outline: none; }
.rcard:hover, .rcard:focus-visible { transform: translateY(-3px); border-color: var(--r-accent); box-shadow: 0 0.75rem 2rem -0.75rem var(--r-glow); }
.rcard.hidden { opacity: 0.5; }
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
.pchip.look { display: inline-flex; align-items: center; gap: 0.35rem; border-style: dashed; color: var(--r-accent); }
.note { margin: 0.35rem 0 0; font-size: 0.75rem; color: var(--r-text-dim); }
.star { font-size: 0.75rem; color: var(--r-accent); border: 1px solid var(--r-line); border-radius: 999px; padding: 0.05rem 0.5rem; }
.sub { color: var(--r-text-dim); font-size: 0.8125rem; display: flex; flex-wrap: wrap; gap: 0.25rem; }
.rempty { text-align: center; padding: 3rem 1rem; color: var(--r-text-dim); border: 1px dashed var(--r-line); border-radius: 1rem; display: grid; gap: 1rem; justify-items: center; }
.rempty .big { font-size: 2.5rem; }
.rerror { color: #fca5a5; }
.lastlook { margin-top: 0.15rem; }
.lastlook .warn { color: #fbbf24; }
.rfade-enter-active, .rfade-leave-active { transition: opacity 0.25s, transform 0.25s; }
.rfade-enter-from, .rfade-leave-to { opacity: 0; transform: scale(0.97); }
/* details sheet */
.rsheet-wrap { position: fixed; inset: 0; z-index: 110; background: color-mix(in srgb, var(--r-bg) 80%, transparent); backdrop-filter: blur(6px);
  display: flex; justify-content: center; align-items: flex-start; padding: 4vh 1rem; overflow-y: auto; min-height: 0; color: var(--r-text); }
.rsheet { position: relative; width: min(64rem, 100%); background: var(--r-panel); border: 1px solid var(--r-line); border-radius: 1.25rem; padding: 1rem; box-shadow: 0 2rem 5rem -2rem var(--r-glow); }
.rclose { position: absolute; top: -0.75rem; inset-inline-end: -0.75rem; z-index: 2; width: 2.25rem; height: 2.25rem; border-radius: 50%; border: 1px solid var(--r-line);
  background: var(--r-bg); color: var(--r-text); display: grid; place-items: center; cursor: pointer; }
.rdetails { padding: 1rem 0.25rem 0.25rem; }
.rhead { display: flex; gap: 1rem; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; }
.rhead h2 { margin: 0.35rem 0 0.25rem; font-size: 1.35rem; }
.badge-site { font-size: 0.6875rem; font-weight: 800; letter-spacing: 0.08em; text-transform: uppercase; color: var(--r-accent); border: 1px solid var(--r-line); border-radius: 0.35rem; padding: 0.1rem 0.45rem; }
.racts { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; }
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
