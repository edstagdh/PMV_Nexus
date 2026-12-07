<script setup>
// 3.17.0: a performer on ThePornDB, FansDB and StashDB, one row each and the same actions for all
// three (backend/library_mixins/site_matching.py): linked (open it, Refresh, Wrong person?, Unlink)
// or not (to review / not found / left alone / not looked up yet: Find…, Not on <site>).
// 3.17.6: one search for every site the name isn't linked on, at the same time; each site's
// results open under its row.
import { t } from "../lib/i18n.js";
import { ref, computed, watch } from "vue";
import Icon from "./Icon.vue";
import SitePicker from "./SitePicker.vue";
import { api, qs } from "../lib/api.js";
import { toast } from "../stores/toast.js";
import { askConfirm } from "../stores/confirm.js";

const props = defineProps({ name: String, sites: { type: Array, default: () => [] }, canManage: Boolean });
const emit = defineEmits(["changed"]);
const open = ref("");      // the site whose picker is open
const busy = ref("");
const q = ref(props.name);
const found = ref({});     // site -> results of the search for all sites
const searchable = computed(() => props.sites.filter((s) => s.configured && s.status !== "linked"));
watch(() => props.name, (n) => { q.value = n; found.value = {}; });

async function searchAll() {
  const text = q.value.trim();
  if (!text) return;
  busy.value = "search";
  const sites = searchable.value;
  const got = await Promise.allSettled(sites.map((s) => api(`/api/performer-sites/search?${qs({ site: s.site, q: text })}`)));
  const next = {};
  got.forEach((r, i) => {
    if (r.status === "fulfilled") next[sites[i].site] = r.value.results;
    else toast(t("{site}: {error}", { site: sites[i].label, error: r.reason?.message || t("Search failed") }), { type: "error" });
  });
  found.value = next;
  open.value = "";
  busy.value = "";
}
function shown(s) { return open.value === s.site || (s.status !== "linked" && found.value[s.site]); }
function toggle(s) {
  if (shown(s)) { open.value = ""; const f = { ...found.value }; delete f[s.site]; found.value = f; }
  else open.value = s.site;
}

const STATUS = {
  review: (s) => t("{n} possible — pick one", { n: s.candidates.length }),
  none: () => t("Not found"), skipped: () => t("Left alone"), unchecked: () => t("Not looked up yet"),
};
async function act(s, action) {
  busy.value = `${s.site}:${action}`;
  try {
    await api(`/api/performer-sites/${action}`, { method: "POST", body: { name: props.name, site: s.site } });
    toast(action === "refresh" ? t("{site} profile read again", { site: s.label }) : t("Unlinked from {site}", { site: s.label }), { type: "success" });
    emit("changed");
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}
async function unlink(s) {
  if (!(await askConfirm(t("Unlink {name} from {site}? It's left alone there from then on (Find… links it again). Details and photos copied as their own stay.", { name: props.name, site: s.label }), { ok: t("Unlink") }))) return;
  act(s, "unlink");
}
function done() { open.value = ""; found.value = {}; emit("changed"); }
</script>

<template>
  <section class="card panel sites">
    <h3 class="sub">{{ $t("Profiles on the sites") }}</h3>
    <form v-if="canManage && searchable.length > 1" class="all" @submit.prevent="searchAll">
      <input v-model="q" class="input" maxlength="100" :placeholder="$t('Search every site')" :aria-label="$t('Search every site')">
      <button class="btn btn-sm btn-primary" :disabled="!!busy || !q.trim()">{{ busy === "search" ? $t("Searching…") : $t("Search {sites}", { sites: searchable.map((s) => s.label).join(", ") }) }}</button>
    </form>
    <ul class="rows">
      <li v-for="s in sites" :key="s.site" class="row">
        <div class="line">
          <strong class="site">{{ s.label }}</strong>
          <template v-if="s.status === 'linked'">
            <span class="ok-text">✓ {{ s.profile.name }}</span>
            <a v-if="s.profile.url" :href="s.profile.url" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-icon btn-sm" :title="$t('Open on {site}', { site: s.label })"><Icon name="external" :size="14" /></a>
          </template>
          <span v-else-if="!s.configured" class="muted small">{{ $t("No API key (Server Settings → Credentials)") }}</span>
          <span v-else class="muted small" :class="{ accent: s.status === 'review' }">{{ STATUS[s.status]?.(s) }}</span>
          <span class="grow" />
          <template v-if="canManage && s.configured">
            <template v-if="s.status === 'linked'">
              <button class="btn btn-ghost btn-sm" :disabled="!!busy" :title="$t('Read the profile again')" @click="act(s, 'refresh')">{{ busy === `${s.site}:refresh` ? $t("Refreshing…") : $t("Refresh") }}</button>
              <button class="btn btn-ghost btn-sm" :class="{ active: shown(s) }" @click="toggle(s)">{{ $t("Wrong person?") }}</button>
              <button class="btn btn-ghost btn-sm" :disabled="!!busy" @click="unlink(s)">{{ $t("Unlink") }}</button>
            </template>
            <button v-else class="btn btn-sm" :class="{ active: shown(s) }" @click="toggle(s)">
              {{ s.status === "review" ? $t("Pick…") : $t("Find…") }}</button>
          </template>
        </div>
        <SitePicker v-if="shown(s)" :name="name" :site="s.site" :label="s.label" :candidates="s.candidates"
                    :results="found[s.site] || null" :query="found[s.site] ? q.trim() : ''"
                    :can-skip="s.status !== 'linked' && s.status !== 'skipped'" @done="done" />
      </li>
    </ul>
  </section>
</template>

<style scoped>
.sites { display: flex; flex-direction: column; gap: 0.5rem; }
.sub { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-dim); margin: 0; }
.rows { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.5rem; }
.row { display: flex; flex-direction: column; gap: 0.5rem; padding-block: 0.25rem; border-top: 1px solid var(--border); }
.row:first-child { border-top: 0; }
.line { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; font-size: 0.875rem; min-height: 2rem; }
.site { min-width: 6rem; }
.grow { flex: 1; }
.all { display: flex; gap: 0.5rem; flex-wrap: wrap; }
.all .input { flex: 1 1 12rem; height: 2.25rem; }
.small { font-size: 0.8rem; }
.accent { color: var(--accent); }
.btn.active { border-color: var(--accent); color: var(--accent); }
</style>
