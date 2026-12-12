<script setup>
// Management -> Names: every tag / performer / music name with its video
// count. Rename one, or merge a misspelled one into the right one
// ("aurora vael" -> "aurora vale"): every video using it is changed,
// and the fix can be remembered for new videos (backend/library_mixins/names.py).
// Also: likely typos (names a letter or two apart), the remembered fixes,
// and upper/lower case spellings (SpellingsPanel, moved here from Maintenance).
// 3.17.16: tabs for the field (Tags / Performers / Music) and for each part, kept in the address
// (?field=&section=), and "Remove from every video" for any name (the 3.17.8 "Not a performer").
import { t, tn, formatNumber } from "../../lib/i18n.js";
import { askConfirm } from "../../stores/confirm.js";
import { ref, computed, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import Icon from "../../components/Icon.vue";
import SpellingsPanel from "../../components/admin/SpellingsPanel.vue";
import { api, qs } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";

const FIELDS = [
  { key: "tags", label: t("Tags"), intro: t("Rename a tag, merge a misspelled one into the right one, or remove it: every video that has it is changed."),
    all: t("All tags"), find: t("Find a tag") },
  { key: "performers", label: t("Performers"), intro: t("Rename a performer, merge a misspelled one into the right one, or remove it: every video that has it is changed."),
    all: t("All performers"), find: t("Find a performer") },
  { key: "music", label: t("Music"), intro: t("Rename a music name, merge a misspelled one into the right one, or remove it: every video that has it is changed."),
    all: t("All music"), find: t("Find a music name") },
];
const SECTIONS = ["all", "typos", "spellings", "fixes", "removed"];
const route = useRoute();
const router = useRouter();
const field = computed({
  get: () => (FIELDS.some((f) => f.key === route.query.field) ? route.query.field : "tags"),
  set: (v) => router.replace({ query: { ...route.query, field: v } }),
});
const section = computed({
  get: () => (SECTIONS.includes(route.query.section) ? route.query.section : "all"),
  set: (v) => router.replace({ query: { ...route.query, section: v } }),
});
const fieldInfo = computed(() => FIELDS.find((f) => f.key === field.value));
const data = ref(null);
const typos = ref(null);
const error = ref("");
const q = ref("");
const shown = ref(150);
const editing = ref(null); // value being renamed
const target = ref("");
const remember = ref(true);
const busy = ref(false);

// "Not the same" answers for suggested typos stay in this browser.
const DISMISS_KEY = "pmv-names-not-typos";
function loadDismissed() { try { return new Set(JSON.parse(localStorage.getItem(DISMISS_KEY) || "[]")); } catch { return new Set(); } }
const dismissed = ref(loadDismissed());
const pairKey = (p) => `${field.value}|${[p.a, p.b].map((s) => s.toLowerCase()).sort().join("|")}`;
function dismiss(p) {
  dismissed.value = new Set([...dismissed.value, pairKey(p)]);
  try { localStorage.setItem(DISMISS_KEY, JSON.stringify([...dismissed.value])); } catch { /* private mode */ }
}

async function load() {
  error.value = "";
  try {
    const [n, typoList] = await Promise.all([
      api(`/api/names?${qs({ field: field.value })}`),
      api(`/api/names/typos?${qs({ field: field.value })}`),
    ]);
    data.value = n;
    typos.value = typoList.pairs;
  } catch (err) { error.value = err.message || t("Could not load the names"); }
}
watch(field, () => { data.value = null; typos.value = null; editing.value = null; q.value = ""; shown.value = 150; load(); }, { immediate: true });

const filtered = computed(() => {
  const s = q.value.trim().toLowerCase();
  const all = data.value?.names || [];
  return s ? all.filter((n) => n.value.toLowerCase().includes(s) || n.shown.toLowerCase().includes(s)) : all;
});
const visibleTypos = computed(() => (typos.value || []).filter((p) => !dismissed.value.has(pairKey(p))));
const sectionTabs = computed(() => [
  { key: "all", label: fieldInfo.value.all, count: data.value?.names.length },
  { key: "typos", label: t("Possible typos"), count: visibleTypos.value.length },
  { key: "spellings", label: t("Spellings") },
  { key: "fixes", label: t("Remembered fixes"), count: data.value?.rules?.length },
  { key: "removed", label: t("Removed"), count: data.value?.dropped?.length },
]);
const countOf = (value) => data.value?.names.find((n) => n.value.toLowerCase() === value.trim().toLowerCase())?.count || 0;

function startEdit(n) { editing.value = n.value; target.value = n.shown !== n.value ? n.shown : n.value; remember.value = true; }

async function rename(old, to, rememberIt = remember.value) {
  to = to.trim();
  if (!to) return;
  // Same name in other capitals (3.3.0): every video gets this writing, and it's the one shown.
  const caseOnly = to.toLowerCase() === old.toLowerCase();
  if (caseOnly && to === old && data.value?.names.find((n) => n.value === old)?.shown === old) return;
  const into = caseOnly ? 0 : countOf(to);
  const msg = caseOnly
    ? t("Write “{old}” as “{new}” in every video (all its writings)?", { old, new: to })
    : into
    ? tn("Merge “{old}” into “{new}”? Every video with “{old}” gets “{new}” instead ({new} already has {n} video).",
      "Merge “{old}” into “{new}”? Every video with “{old}” gets “{new}” instead ({new} already has {n} videos).", into, { old, new: to })
    : t("Rename “{old}” to “{new}” in every video?", { old, new: to });
  if (!(await askConfirm(msg, { ok: into ? t("Merge") : t("Rename") }))) return;
  busy.value = true;
  try {
    const r = await api("/api/names/rename", { method: "POST", body: { field: field.value, old, new: to, remember: rememberIt } });
    toast(tn("“{old}” → “{new}” in {n} video", "“{old}” → “{new}” in {n} videos", r.videos, { old, new: to }), { type: "success" });
    editing.value = null;
    await load();
  } catch (err) { toast(err.message || t("Could not rename"), { type: "error" }); }
  finally { busy.value = false; }
}
// 3.17.16: any name off every video, now and later (the 3.17.8 "Not a performer" for all three fields)
async function removeName(n) {
  const ok = await askConfirm(tn("“{name}” is taken off {n} video, and off every video downloaded or synced later. The Removed tab can put it back.",
    "“{name}” is taken off {n} videos, and off every video downloaded or synced later. The Removed tab can put it back.", n.count, { name: n.shown }),
  { title: t("Remove from every video?"), ok: t("Remove from every video"), danger: true });
  if (!ok) return;
  busy.value = true;
  try {
    const r = await api("/api/names/drop", { method: "POST", body: { field: field.value, name: n.value } });
    toast(tn("Removed “{name}” from {n} video", "Removed “{name}” from {n} videos", r.videos, { name: r.name }), { type: "success" });
    await load();
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = false; }
}
// 3.17.8: names marked "Not a performer" (Performers page) -- kept off every video; Put back
async function putBack(d) {
  try {
    const r = await api("/api/names/dropped/restore", { method: "POST", body: { field: field.value, name: d.name } });
    toast(tn("“{name}” put back on {n} video", "“{name}” put back on {n} videos", r.videos, { name: r.name }), { type: "success" });
    await load();
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
}
async function forget(rule) {
  try {
    await api("/api/names/rules/delete", { method: "POST", body: { field: field.value, old: rule.old } });
    toast(t("Fix forgotten — videos keep their current names"));
    await load();
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
}
</script>

<template>
  <div class="page names">
    <div class="top">
      <p class="muted small intro">{{ fieldInfo.intro }}
        <Tx msg="With {remember}, the same misspelling is shown fixed on videos added later too."><template #remember><strong>{{ $t("Remember") }}</strong></template></Tx></p>
    </div>
    <div class="tabs" role="tablist" :aria-label="$t('Names')">
      <button v-for="f in FIELDS" :key="f.key" type="button" role="tab" class="tab" :class="{ active: field === f.key }"
              :aria-selected="field === f.key" @click="field = f.key">{{ f.label }}</button>
    </div>
    <div class="tabs subtabs" role="tablist" :aria-label="fieldInfo.label">
      <button v-for="s in sectionTabs" :key="s.key" type="button" role="tab" class="tab" :class="{ active: section === s.key }"
              :aria-selected="section === s.key" @click="section = s.key">{{ s.label }}<span v-if="s.count" class="count">{{ formatNumber(s.count) }}</span></button>
    </div>
    <p v-if="error" class="error-text">{{ error }}</p>

    <section v-if="section === 'typos'" class="card block">
      <h2>{{ $t("Possible typos") }} <span class="count">{{ visibleTypos.length }}</span></h2>
      <p class="muted small">{{ $t("Names only a letter or two apart. Merge the wrong one into the right one, or mark them as different.") }}</p>
      <div v-if="!typos" class="skeleton" style="height: 4rem; border-radius: var(--radius)" />
      <p v-else-if="!visibleTypos.length" class="muted small">{{ $t("No possible typos.") }}</p>
      <ul v-else class="pairs">
        <li v-for="p in visibleTypos.slice(0, 50)" :key="pairKey(p)">
          <span class="pair"><span class="nm">{{ p.b }}</span><span class="muted">{{ p.b_count }}</span>
            <Icon name="right" :size="14" /><span class="nm good">{{ p.a }}</span><span class="muted">{{ p.a_count }}</span></span>
          <span class="acts">
            <button class="btn btn-sm btn-primary" :disabled="busy" @click="rename(p.b, p.a, true)">{{ $t("Merge into “{name}”", { name: p.a }) }}</button>
            <button class="btn btn-ghost btn-sm" :disabled="busy" @click="rename(p.a, p.b, true)">{{ $t("Other way") }}</button>
            <button class="btn btn-ghost btn-sm" @click="dismiss(p)">{{ $t("Not the same") }}</button>
          </span>
        </li>
      </ul>
    </section>

    <section v-else-if="section === 'all'" class="card block">
      <div class="block-head">
        <h2>{{ fieldInfo.all }} <span v-if="data" class="count">{{ data.names.length }}</span></h2>
        <input v-model="q" class="input search" type="search" :placeholder="fieldInfo.find" :aria-label="fieldInfo.find">
      </div>
      <div v-if="!data" class="skeleton" style="height: 6rem; border-radius: var(--radius)" />
      <p v-else-if="!filtered.length" class="muted small">{{ $t("Nothing matches.") }}</p>
      <ul v-else class="list">
        <li v-for="n in filtered.slice(0, shown)" :key="n.value">
          <template v-if="editing === n.value">
            <form class="edit" @submit.prevent="rename(n.value, target)">
              <span class="nm">{{ n.value }}</span><Icon name="right" :size="14" />
              <input v-model="target" class="input" list="names-all" maxlength="120" :aria-label="$t('New name')" autofocus>
              <label class="switch small"><input v-model="remember" type="checkbox">{{ $t("Remember") }}</label>
              <!-- 3.3.0: a change of upper/lower case only ("Pmv" -> "PMV") counts as a change -->
              <button class="btn btn-sm btn-primary" :disabled="busy || !target.trim() || (target.trim() === n.value && n.shown === n.value)">
                {{ countOf(target) && target.trim().toLowerCase() !== n.value.toLowerCase() ? $t("Merge") : $t("Rename") }}</button>
              <button type="button" class="btn btn-ghost btn-sm" @click="editing = null">{{ $t("Cancel") }}</button>
            </form>
          </template>
          <template v-else>
            <span class="nm">{{ n.value }}</span>
            <span v-if="n.shown !== n.value" class="muted small">{{ $t("shown as “{name}”", { name: n.shown }) }}</span>
            <span class="muted small cnt">{{ $tn("{n} video", "{n} videos", n.count) }}</span>
            <button class="btn btn-ghost btn-sm" @click="startEdit(n)"><Icon name="edit" :size="14" />{{ $t("Rename / merge") }}</button>
            <button class="btn btn-ghost btn-sm btn-danger" :disabled="busy" :title="$t('Take it off every video, now and later')"
                    @click="removeName(n)"><Icon name="trash" :size="14" />{{ $t("Remove") }}</button>
          </template>
        </li>
      </ul>
      <datalist id="names-all"><option v-for="n in (data?.names || []).slice(0, 2000)" :key="n.value" :value="n.value" /></datalist>
      <button v-if="filtered.length > shown" class="btn btn-sm more" @click="shown += 300">{{ $t("Show more ({n} left)", { n: formatNumber(filtered.length - shown) }) }}</button>
    </section>

    <section v-else-if="section === 'fixes'" class="card block">
      <h2>{{ $t("Remembered fixes") }} <span v-if="data?.rules?.length" class="count">{{ data.rules.length }}</span></h2>
      <p class="muted small">{{ $t("These misspellings are shown fixed wherever they turn up (new downloads, syncs). Forgetting one doesn't change any video.") }}</p>
      <p v-if="data && !data.rules.length" class="muted small">{{ $t("No remembered fixes.") }}</p>
      <ul v-else-if="data" class="list">
        <li v-for="r in data.rules" :key="r.old">
          <span class="nm">{{ r.old }}</span><Icon name="right" :size="14" /><span class="nm good">{{ r.new }}</span>
          <button class="btn btn-ghost btn-sm" style="margin-inline-start: auto" @click="forget(r)">{{ $t("Forget") }}</button>
        </li>
      </ul>
    </section>

    <section v-else-if="section === 'removed'" class="card block">
      <h2>{{ $t("Removed from every video") }} <span v-if="data?.dropped?.length" class="count">{{ data.dropped.length }}</span></h2>
      <p class="muted small">{{ $t("Removed here, or marked as not a performer (Performers page → ⋮): taken off every video, and off every video downloaded or synced later. Put back returns it to the videos it was taken off.") }}</p>
      <p v-if="data && !data.dropped.length" class="muted small">{{ $t("Nothing removed.") }}</p>
      <ul v-else-if="data" class="list">
        <li v-for="d in data.dropped" :key="d.name">
          <span class="nm">{{ d.name }}</span>
          <span class="muted small">{{ $tn("taken off {n} video", "taken off {n} videos", d.videos) }}<template v-if="d.by"> · {{ d.by }}</template></span>
          <button class="btn btn-ghost btn-sm" style="margin-inline-start: auto" @click="putBack(d)">{{ $t("Put back") }}</button>
        </li>
      </ul>
    </section>

    <SpellingsPanel v-else-if="section === 'spellings'" :field="field" />
  </div>
</template>

<style scoped>
.top { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; flex-wrap: wrap; }
.intro { margin: 0; max-width: 46rem; }
.subtabs { margin-top: -0.5rem; }
.subtabs .tab { font-size: 0.8rem; padding: 0.5rem 0.75rem; display: inline-flex; align-items: center; gap: 0.375rem; }
.block { padding: 1rem 1.125rem; display: flex; flex-direction: column; gap: 0.625rem; }
.block h2 { font-size: 1.05rem; display: flex; align-items: center; gap: 0.5rem; }
.block p { margin: 0; }
.block-head { display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; }
.search { max-width: 18rem; height: 2.25rem; }
.small { font-size: 0.8rem; }
.count { font-size: 0.72rem; font-weight: 700; background: var(--panel-hover); border-radius: 999px; padding: 0.05rem 0.5rem; color: var(--text-2); }
.list, .pairs { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; max-height: 34rem; overflow-y: auto; }
.list li, .pairs li { display: flex; align-items: center; gap: 0.625rem; padding: 0.4rem 0.5rem; border-bottom: 1px solid var(--border); flex-wrap: wrap; min-height: 2.6rem; }
.nm { font-weight: 600; overflow-wrap: anywhere; }
.nm.good { color: var(--success); }
.cnt { margin-inline-start: auto; }
.pair { display: inline-flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; flex: 1; min-width: 14rem; }
.acts { display: flex; gap: 0.375rem; flex-wrap: wrap; }
.edit { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; width: 100%; }
.edit .input { flex: 1 1 14rem; height: 2.1rem; }
.more { align-self: flex-start; }
</style>
