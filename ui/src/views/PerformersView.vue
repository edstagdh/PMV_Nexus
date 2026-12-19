<script setup>
// Performers (2.17.0): everyone in the library's videos. Performers matched to
// a profile (3.17.0: ThePornDB, StashDB or FansDB) always come first, then the others (grey placeholder
// unless someone added a photo of them). Search, sort and a filter. 3.14.0: in pages
// (was "Show more"), the page and the search in the address (?page=, ?q=) so Back from a
// performer comes back to the same page; "Per page" is remembered (My Settings).
import { t, formatNumber } from "../lib/i18n.js";
import { ref, computed, watch, onMounted, onBeforeUnmount } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
import PerformerPlaceholder from "../components/PerformerPlaceholder.vue";
import MultiSelect from "../components/MultiSelect.vue";
import PageNav from "../components/PageNav.vue";
import ActionMenu from "../components/ActionMenu.vue";
import { session, savePref, PREF_OPTIONS, hasPermission } from "../stores/session.js";
import { api } from "../lib/api.js";
import { askConfirm } from "../stores/confirm.js";
import { toast } from "../stores/toast.js";
import { onLibraryChange } from "../stores/live.js";
import { isFavorite, loadBadges } from "../stores/performerBadges.js";

// Sort by a field, either way (2.31.0); each field starts in its natural direction.
const SORTS = [
  { key: "videos", label: t("Videos"), dir: "desc", asc: t("Fewest videos first"), desc: t("Most videos first") },
  { key: "name", label: t("Name"), dir: "asc", asc: t("A to Z"), desc: t("Z to A") },
  // 3.6.0: your favourites first (or last), then most videos.
  { key: "favorites", label: t("Favourites"), dir: "desc", asc: t("Favourites last"), desc: t("Favourites first") },
];
const SHOWS = [
  { key: "all", label: t("Everyone") },
  // 3.17.0: matched to any profile site (ThePornDB, StashDB, FansDB) -- not everyone is on every
  // site, and not every install has every site's key
  { key: "matched", label: t("Matched") },
  { key: "unmatched", label: t("Not matched") },
  { key: "favorites", label: t("♥ Favourites") },
];
const PREF = "pmv-performers-view";
let saved = {};
try { saved = JSON.parse(localStorage.getItem(PREF) || "{}"); } catch { /* private mode */ }

const route = useRoute();
const router = useRouter();
const all = ref(null);
const error = ref("");
const q = ref(String(route.query.q || ""));
const sortOf = (key) => SORTS.find((s) => s.key === key);
// "fewest" was its own choice before 2.31.0: it's Videos, ascending.
const sort = ref(saved.sort === "fewest" ? "videos" : sortOf(saved.sort) ? saved.sort : "videos");
const dir = ref(saved.sort === "fewest" ? "asc" : saved.dir === "asc" || saved.dir === "desc" ? saved.dir : sortOf(sort.value).dir);
const OLD_SHOW = { linked: "matched", unlinked: "unmatched" };   // before 3.17.0
const show = ref(SHOWS.some((s) => s.key === (OLD_SHOW[saved.show] || saved.show)) ? (OLD_SHOW[saved.show] || saved.show) : "all");
// ---- pages (3.14.0)
const perPage = computed(() => session.prefs.performersPageSize || 120);
const page = computed(() => Math.max(1, parseInt(route.query.page, 10) || 1));
function setQuery(changes, push = false) {   // page / q in the address; anything else changing = page 1
  const query = { ...route.query, ...changes };
  for (const k of Object.keys(query)) if (query[k] === "" || query[k] == null || (k === "page" && Number(query[k]) <= 1)) delete query[k];
  router[push ? "push" : "replace"]({ query });
}
function goPage(n) { setQuery({ page: n }, true); window.scrollTo({ top: 0 }); }
const firstPage = () => { if (route.query.page) setQuery({ page: null }); };
function setSort(key) { sort.value = key; dir.value = sortOf(key).dir; }
watch([sort, dir, show], () => {
  firstPage();
  try { localStorage.setItem(PREF, JSON.stringify({ sort: sort.value, dir: dir.value, show: show.value })); } catch { /* private mode */ }
});
watch(q, (v) => setQuery({ q: v.trim() ? v : null, page: null }));
watch(() => route.query.q, (v) => { if ((v || "") !== q.value) q.value = String(v || ""); });

// 3.17.8: ⋮ on a performer not matched to any site -- "Not a performer" (a singer tagged as one):
// off every video now and on the ones that come later; Management -> Names can put it back.
const canNames = hasPermission("names.manage");
function cardActions(p) {
  return [{ key: "drop", icon: "trash", danger: true, label: t("Not a performer — remove from all videos"), run: () => dropName(p) }];
}
async function dropName(p) {
  const ok = await askConfirm(t("“{name}” is taken off all {n} videos, and off every video downloaded or synced later. Management → Names can put it back.", { name: p.name, n: p.videos }),
    { title: t("Not a performer?"), ok: t("Remove from all videos"), danger: true });
  if (!ok) return;
  try {
    const r = await api("/api/names/drop", { method: "POST", body: { field: "performers", name: p.name } });
    toast(t("“{name}” taken off {n} videos", { name: r.name, n: r.videos }), { type: "success" });
    await load();
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
}

async function load() {
  try { all.value = (await api("/api/performers/browse")).performers; error.value = ""; }
  catch (err) { error.value = err.message || t("Could not load the performers"); }
}
let timer = null;
let stop = null;
onMounted(() => {
  load();
  loadBadges();
  // A performer linked, a photo added, videos added or removed: reload quietly.
  stop = onLibraryChange((c) => {
    if (!c || c.some((id) => id === "performers" || String(id).startsWith("performer:"))) { clearTimeout(timer); timer = setTimeout(load, 1500); }
  });
});
onBeforeUnmount(() => { stop?.(); clearTimeout(timer); });

const collator = new Intl.Collator(undefined, { sensitivity: "base", numeric: true });

// ---- detail filters (2.18.0): ThePornDB's facts; a performer without the detail is left out
// while that filter is set. Kept for this browser tab (sessionStorage).
const FKEY = "pmv-performers-filters";
const EMPTY = { gender: [], nationality: [], ethnicity: [], hair: [], eyes: [], cup: [],
  ageMin: null, ageMax: null, heightMin: null, heightMax: null, weightMin: null, weightMax: null,
  active: "any", enhanced: "any", tattoos: "any", piercings: "any" };
let savedF = {};
try { savedF = JSON.parse(sessionStorage.getItem(FKEY) || "{}"); } catch { /* private mode */ }
const f = ref({ ...EMPTY, ...savedF });
const showFilters = ref(false);
watch(f, (v) => { firstPage(); try { sessionStorage.setItem(FKEY, JSON.stringify(v)); } catch { /* private mode */ } }, { deep: true });
const CHOICES = [
  { key: "gender", label: t("Gender"), field: "gender_label" },
  { key: "nationality", label: t("Nationality"), field: "nationality" },
  { key: "ethnicity", label: t("Ethnicity"), field: "ethnicity" },
  { key: "hair", label: t("Hair"), field: "hair" },
  { key: "eyes", label: t("Eyes"), field: "eyes" },
  { key: "cup", label: t("Cup size"), field: "cup" },
];
const RANGES = [
  { key: "age", label: t("Age"), field: "age", unit: "years" },
  { key: "height", label: t("Height"), field: "height", unit: "cm" },
  { key: "weight", label: t("Weight"), field: "weight", unit: "kg" },
];
const YES_NO = [
  { key: "active", label: t("Still active"), field: "active", yes: t("Active"), no: t("Retired") },
  { key: "enhanced", label: t("Enhanced breasts"), field: "enhanced", yes: t("Yes"), no: t("No") },
  { key: "tattoos", label: t("Tattoos"), field: "tattoos", yes: t("Yes"), no: t("No") },
  { key: "piercings", label: t("Piercings"), field: "piercings", yes: t("Yes"), no: t("No") },
];
const options = computed(() => {
  const out = {};
  for (const c of CHOICES) {
    out[c.key] = [...new Set((all.value || []).map((p) => p[c.field]).filter(Boolean))].sort(collator.compare);
  }
  return out;
});
const known = (field) => (all.value || []).some((p) => p[field] !== null && p[field] !== undefined);
const activeFilters = computed(() => {
  const v = f.value;
  return CHOICES.filter((c) => v[c.key].length).length
    + RANGES.filter((r) => v[`${r.key}Min`] != null || v[`${r.key}Max`] != null).length  // i18n-ignore
    + YES_NO.filter((y) => v[y.key] !== "any").length;
});
function clearFilters() { f.value = { ...EMPTY }; }
function passes(p) {
  const v = f.value;
  for (const c of CHOICES) if (v[c.key].length && !v[c.key].includes(p[c.field])) return false;
  for (const r of RANGES) {
    const lo = v[`${r.key}Min`], hi = v[`${r.key}Max`];  // i18n-ignore
    if (lo == null && hi == null) continue;
    const n = p[r.field];
    if (n == null || (lo != null && n < lo) || (hi != null && n > hi)) return false;
  }
  for (const y of YES_NO) if (v[y.key] !== "any" && p[y.field] !== (v[y.key] === "yes")) return false;
  return true;
}
const num = (e) => (e.target.value === "" ? null : Number(e.target.value));

// A favourite (3.6.0): any of their names is one of yours (their page favourites all of them).
const fav = (p) => isFavorite(p.link) || isFavorite(p.name);
const matched = (p) => p.matched ?? p.linked;
const SITE_NAMES = { tpdb: "ThePornDB", stashdb: "StashDB", fansdb: "FansDB", pmvstash: "PMVStash" };   // i18n-ignore: site names
const sitesOf = (p) => (p.sites || []).map((b) => SITE_NAMES[b] || b).join(" · ");
const SHOW_TEST = { all: () => true, matched, unmatched: (p) => !matched(p), favorites: fav };
const list = computed(() => {
  const s = q.value.trim().toLowerCase();
  const rows = (all.value || []).filter((p) => SHOW_TEST[show.value](p)
    && (!s || p.name.toLowerCase().includes(s) || p.link.toLowerCase().includes(s)) && passes(p));
  const sign = dir.value === "asc" ? 1 : -1;
  const mostVideos = (a, b) => (b.videos - a.videos) || collator.compare(a.name, b.name);
  const by = {
    videos: (a, b) => sign * (a.videos - b.videos) || collator.compare(a.name, b.name),
    name: (a, b) => sign * collator.compare(a.name, b.name),
    favorites: (a, b) => sign * (fav(a) - fav(b)) || mostVideos(a, b),
  }[sort.value];
  // Matched first, always -- except when sorting by favourites, which come first (or last) on their own.
  if (sort.value === "favorites") return rows.sort(by);
  return rows.sort((a, b) => (matched(b) - matched(a)) || by(a, b));
});
const counts = computed(() => ({
  matched: (all.value || []).filter(matched).length,
  unmatched: (all.value || []).filter((p) => !matched(p)).length,
  favorites: (all.value || []).filter(fav).length,
}));
const totalPages = computed(() => Math.max(1, Math.ceil(list.value.length / perPage.value)));
const pageNow = computed(() => Math.min(page.value, totalPages.value));   // fewer pages now (a filter, a reload): the last one
const start = computed(() => (pageNow.value - 1) * perPage.value);
const onPage = computed(() => list.value.slice(start.value, start.value + perPage.value));
// Where the "not matched" part starts, for a divider line.
const firstUnlinked = computed(() => (show.value === "all" && sort.value !== "favorites" ? list.value.findIndex((p) => !matched(p)) : -1));
// 3.17.1: a square photo (FansDB / StashDB often have only one) is shown whole in the 2:3 frame.
const fitSquare = (e) => e.target.classList.toggle("fit", e.target.naturalHeight < e.target.naturalWidth * 1.1);
</script>

<template>
  <div class="page performers">
    <div class="toolbar">
      <div class="search-wrap">
        <Icon name="search" :size="16" />
        <input v-model="q" class="input" type="search" :placeholder="$t('Find a performer')" :aria-label="$t('Find a performer')">
      </div>
      <div class="seg" role="group" :aria-label="$t('Show')">
        <button v-for="s in SHOWS" :key="s.key" class="btn btn-sm" :class="{ 'btn-primary': show === s.key }" @click="show = s.key">
          {{ s.label }}<span v-if="all && s.key !== 'all'" class="n">{{ counts[s.key] }}</span>
        </button>
      </div>
      <RouterLink :to="{ name: 'wall' }" class="btn btn-sm" :title="$t('Who appears with whom, as a 3D graph')"><Icon name="share" :size="14" />{{ $t("Connections") }}</RouterLink>
      <div class="sortbox">
        <select :value="sort" class="input sort" :aria-label="$t('Sort by')" @change="setSort($event.target.value)">
          <option v-for="s in SORTS" :key="s.key" :value="s.key">{{ s.label }}</option>
        </select>
        <button class="btn btn-icon" :title="sortOf(sort)[dir]" :aria-label="`Order: ${sortOf(sort)[dir]}`"
                @click="dir = dir === 'asc' ? 'desc' : 'asc'">
          <Icon :name="dir === 'asc' ? 'sortAsc' : 'sortDesc'" />
        </button>
      </div>
      <button class="btn" :class="{ active: showFilters }" :aria-expanded="showFilters" @click="showFilters = !showFilters">
        <Icon name="filter" :size="16" />{{ $t("Filters") }}<span v-if="activeFilters" class="badge-n">{{ activeFilters }}</span>
      </button>
    </div>
    <section v-if="showFilters && all" class="card pfilters">
      <div v-for="c in CHOICES.filter((c) => options[c.key].length)" :key="c.key" class="field">
        <label class="field-title" :for="`pf-${c.key}`">{{ c.label }}</label>
        <MultiSelect v-model="f[c.key]" :input-id="`pf-${c.key}`" :options="options[c.key]" :placeholder="$t('Any {field}', { field: c.label.toLowerCase() })" />
      </div>
      <div v-for="r in RANGES.filter((r) => known(r.field))" :key="r.key" class="field">
        <span>{{ r.label }} ({{ r.unit }})</span>
        <div class="range">
          <input class="input" type="number" min="0" :placeholder="$t('Min')" :value="f[`${r.key}Min`] ?? ''" :aria-label="$t('{name} from', { name: r.label })"
                 @change="f[`${r.key}Min`] = num($event)">
          <span class="muted">{{ $t("to") }}</span>
          <input class="input" type="number" min="0" :placeholder="$t('Max')" :value="f[`${r.key}Max`] ?? ''" :aria-label="$t('{name} to', { name: r.label })"
                 @change="f[`${r.key}Max`] = num($event)">
        </div>
      </div>
      <div v-for="y in YES_NO.filter((y) => known(y.field))" :key="y.key" class="field">
        <span>{{ y.label }}</span>
        <div class="seg">
          <button v-for="o in [['any', $t('Any')], ['yes', y.yes], ['no', y.no]]" :key="o[0]" type="button" class="btn btn-sm"
                  :class="{ 'btn-primary': f[y.key] === o[0] }" @click="f[y.key] = o[0]">{{ o[1] }}</button>
        </div>
      </div>
      <p v-if="!CHOICES.some((c) => options[c.key].length) && !RANGES.some((r) => known(r.field))" class="muted small">
        {{ $t("No details to filter by yet — they come from ThePornDB profiles.") }}</p>
      <div class="pf-foot">
        <span class="muted small">{{ $t("Details come from ThePornDB; performers without a detail are hidden while it's filtered on.") }}</span>
        <button class="btn btn-sm" :disabled="!activeFilters" @click="clearFilters">{{ $t("Clear filters") }}</button>
      </div>
    </section>
    <p v-if="error" class="error-text">{{ error }}</p>
    <div v-if="!all" class="grid">
      <div v-for="n in 12" :key="n" class="skeleton" style="aspect-ratio: 2 / 3; border-radius: var(--radius)" />
    </div>
    <template v-else>
      <div class="count-row">
        <p class="muted small">{{ $tn("{n} performer", "{n} performers", list.length) }}
          <template v-if="show === 'all' && sort !== 'favorites'"> {{ $t("· matched first") }}</template>
          <template v-if="totalPages > 1"> · {{ $t("{from}–{to} shown", { from: formatNumber(start + 1), to: formatNumber(start + onPage.length) }) }}</template></p>
        <PageNav :page="pageNow" :total-pages="totalPages" @go="goPage" />
      </div>
      <p v-if="!list.length" class="muted">{{ $t("Nobody matches.") }}</p>
      <div class="grid">
        <template v-for="(p, n) in onPage" :key="p.name + p.linked">
          <div v-if="start + n === firstUnlinked && start + n > 0" class="divider"><span>{{ $t("Not matched") }}</span></div>
          <div class="card-wrap">
          <RouterLink :to="{ name: 'performer', params: { name: p.link } }" class="card-p" :title="sitesOf(p) ? `${p.name} — ${sitesOf(p)}` : p.name">
            <span class="pic">
              <img v-if="p.photo" :src="p.photo" alt="" loading="lazy" decoding="async" @load="fitSquare" @error="p.photo = null">
              <PerformerPlaceholder v-else :gender="p.gender" />
            </span>
            <span class="name"><span v-if="fav(p)" class="fav-mark" :title="$t('One of your favourites')">♥ </span>{{ p.name }}</span>
            <span class="meta muted">{{ $tn("{n} video", "{n} videos", p.videos) }}<template v-if="p.names > 1"> · {{ $t("{n} names", { n: p.names }) }}</template></span>
          </RouterLink>
          <span v-if="canNames && !matched(p)" class="card-menu"><ActionMenu :list="cardActions(p)" /></span>
          </div>
        </template>
      </div>
      <footer v-if="list.length" class="foot">
        <PageNav :page="pageNow" :total-pages="totalPages" @go="goPage" />
        <label class="page-size muted">
          {{ $t("Per page") }}
          <select class="select" :value="perPage" @change="savePref('performersPageSize', Number($event.target.value)); firstPage()">
            <option v-for="n in PREF_OPTIONS.PERFORMER_PAGE_SIZES" :key="n" :value="n">{{ n }}</option>
          </select>
        </label>
      </footer>
    </template>
  </div>
</template>

<style scoped>
.toolbar { display: flex; gap: 0.625rem; align-items: center; flex-wrap: wrap; }
.search-wrap { position: relative; flex: 1 1 16rem; max-width: 26rem; display: flex; align-items: center; }
.search-wrap svg { position: absolute; inset-inline-start: 0.7rem; color: var(--text-dim); pointer-events: none; }
.search-wrap .input { padding-inline-start: 2.1rem; width: 100%; height: 2.4rem; }
.seg { display: flex; gap: 0.375rem; flex-wrap: wrap; }
.fav-mark { color: var(--chip-female, #ec4899); }
.n { margin-inline-start: 0.35rem; font-size: 0.72rem; opacity: 0.75; }
.sortbox { display: flex; gap: 0.25rem; }
.sort { width: auto; height: 2.4rem; }
.sortbox .btn { height: 2.4rem; }
.badge-n { margin-inline-start: 0.35rem; background: var(--accent); color: #fff; border-radius: 999px; font-size: 0.7rem; padding: 0 0.4rem; }
.pfilters { padding: 1rem 1.125rem; display: grid; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr)); gap: 0.875rem 1.25rem; }
.range { display: flex; align-items: center; gap: 0.4rem; }
.range .input { width: 100%; min-width: 0; }
.pf-foot { grid-column: 1 / -1; display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; flex-wrap: wrap;
  border-top: 1px solid var(--border); padding-top: 0.75rem; }
.small { font-size: 0.8rem; margin: 0; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(9.5rem, 1fr)); gap: 1rem 0.875rem; }
.divider { grid-column: 1 / -1; display: flex; align-items: center; gap: 0.75rem; color: var(--text-dim); font-size: 0.75rem;
  text-transform: uppercase; letter-spacing: 0.06em; margin-top: 0.5rem; }
.divider::before, .divider::after { content: ""; flex: 1; height: 1px; background: var(--border); }
.card-wrap { position: relative; min-width: 0; }
.card-menu { position: absolute; top: 0.3rem; right: 0.3rem; border-radius: var(--radius-sm); background: rgb(0 0 0 / 0.5); color: #fff; opacity: 0; transition: opacity 0.15s; }
.card-wrap:hover .card-menu, .card-menu:focus-within, .card-menu:has(.active) { opacity: 1; }
@media (hover: none) { .card-menu { opacity: 1; } }
.card-p { display: flex; flex-direction: column; gap: 0.3rem; color: var(--text); text-decoration: none; min-width: 0; }
.pic { display: block; aspect-ratio: 2 / 3; border-radius: var(--radius); overflow: hidden; background: var(--panel-2); transition: transform 0.15s, box-shadow 0.15s; }
.pic img { width: 100%; height: 100%; object-fit: cover; display: block; }
.pic img.fit { object-fit: contain; }
.card-p:hover .pic, .card-p:focus-visible .pic { transform: translateY(-2px); box-shadow: 0 6px 18px rgb(0 0 0 / 0.25); }
.name { font-weight: 650; font-size: 0.9rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.meta { font-size: 0.76rem; }
.count-row { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem 1rem; flex-wrap: wrap; margin-top: 0.75rem; }
.foot { display: flex; align-items: center; justify-content: center; gap: 0.75rem 1.5rem; flex-wrap: wrap; margin-top: 1.25rem; }
.page-size { display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.85rem; }
.page-size .select { width: auto; }
@media (max-width: 560px) { .grid { grid-template-columns: repeat(auto-fill, minmax(7rem, 1fr)); gap: 0.75rem 0.6rem; } }
</style>
