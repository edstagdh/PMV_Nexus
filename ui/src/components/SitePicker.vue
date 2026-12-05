<script setup>
// 3.17.0: pick a performer's profile on ThePornDB, FansDB or StashDB -- the same way for all three
// (backend/library_mixins/site_matching.py): the candidates found by name, or a search; "This is
// the one" links it, "Not on <site>" leaves the name alone there. Profile page and Maintenance.
import { t } from "../lib/i18n.js";
import { ref, computed } from "vue";
import Icon from "./Icon.vue";
import { api, qs } from "../lib/api.js";
import { toast } from "../stores/toast.js";

const props = defineProps({ name: String, site: String, label: String, candidates: { type: Array, default: () => [] },
  canSkip: { type: Boolean, default: true } });
const emit = defineEmits(["done"]);
const q = ref(props.name);
const results = ref(null);
const busy = ref("");
const list = computed(() => results.value || props.candidates);

async function search() {
  busy.value = "search";
  try { results.value = (await api(`/api/performer-sites/search?${qs({ site: props.site, q: q.value.trim() })}`)).results; }
  catch (err) { toast(err.message || t("Search failed"), { type: "error" }); }
  finally { busy.value = ""; }
}
async function act(action, extra = {}) {
  return api(`/api/performer-sites/${action}`, { method: "POST", body: { name: props.name, site: props.site, ...extra } });
}
async function pick(c) {
  busy.value = c.id;
  try {
    await act("link", { id: c.id });
    toast(t("“{name}” linked to {site}: {profile}", { name: props.name, site: props.label, profile: c.disambiguation ? `${c.name} (${c.disambiguation})` : c.name }), { type: "success" });
    emit("done");
  } catch (err) { toast(err.message || t("Could not link"), { type: "error" }); }
  finally { busy.value = ""; }
}
async function skip() {
  busy.value = "skip";
  try { await act("skip"); toast(t("“{name}” left alone on {site}", { name: props.name, site: props.label })); emit("done"); }
  catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}
</script>

<template>
  <div class="picker">
    <ul v-if="list.length" class="cands">
      <li v-for="c in list" :key="c.id">
        <img v-if="c.image" :src="c.image" alt="" loading="lazy" referrerpolicy="no-referrer">
        <span v-else class="noimg"><Icon name="user" :size="20" /></span>
        <span class="info">
          <strong>{{ c.name }}</strong><span v-if="c.disambiguation" class="muted"> ({{ c.disambiguation }})</span>
          <span class="muted small">{{ [c.gender, c.birthday, c.birthplace, c.scenes != null ? $tn("{n} scene", "{n} scenes", c.scenes) : ""].filter(Boolean).join(" · ") }}</span>
          <span v-if="c.aliases?.length" class="muted small">{{ $t("Also: {names}", { names: c.aliases.slice(0, 6).join(", ") }) }}</span>
        </span>
        <a v-if="c.url" :href="c.url" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-icon btn-sm" :title="$t('Open on {site}', { site: label })"><Icon name="external" :size="14" /></a>
        <button class="btn btn-sm btn-primary" :disabled="!!busy" @click="pick(c)">{{ busy === c.id ? $t("Linking…") : $t("This is the one") }}</button>
      </li>
    </ul>
    <p v-else-if="results" class="muted small">{{ $t("Nothing found on {site}.", { site: label }) }}</p>
    <form class="search" @submit.prevent="search">
      <input v-model="q" class="input" maxlength="100" :placeholder="$t('Search {site}', { site: label })" :aria-label="$t('Search {site}', { site: label })">
      <button class="btn btn-sm" :disabled="!!busy || !q.trim()">{{ busy === "search" ? $t("Searching…") : $t("Search") }}</button>
      <button v-if="canSkip" type="button" class="btn btn-ghost btn-sm" :disabled="!!busy" :title="$t('No {site} profile for this name: leave it alone there', { site: label })"
              @click="skip">{{ $t("Not on {site}", { site: label }) }}</button>
    </form>
  </div>
</template>

<style scoped>
.picker { display: flex; flex-direction: column; gap: 0.5rem; }
.cands { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.375rem; }
.cands li { display: flex; align-items: center; gap: 0.625rem; padding: 0.375rem; border: 1px solid var(--border); border-radius: var(--radius); }
.cands img, .noimg { width: 3rem; height: 3rem; border-radius: 50%; object-fit: cover; flex-shrink: 0; background: var(--panel-2); display: grid; place-items: center; color: var(--text-dim); }
.info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.1rem; font-size: 0.875rem; }
.small { font-size: 0.76rem; }
.search { display: flex; gap: 0.5rem; flex-wrap: wrap; }
.search .input { flex: 1 1 12rem; height: 2.25rem; }
@media (max-width: 40rem) { .cands li { flex-wrap: wrap; } }
</style>
