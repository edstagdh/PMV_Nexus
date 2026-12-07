<script setup>
// 3.17.0: pick a performer's profile on ThePornDB, FansDB or StashDB -- the same way for all three
// (backend/library_mixins/site_matching.py): the candidates found by name, or a search; "This is
// the one" links it, "Not on <site>" leaves the name alone there. Profile page and Maintenance.
// 3.17.6: the search row stays on top, the results under it; `results` / `query`: a search made
// for every site at once (SitesPanel).
import { t } from "../lib/i18n.js";
import { ref, computed, watch, onBeforeUnmount } from "vue";
import Icon from "./Icon.vue";
import { api, qs } from "../lib/api.js";
import { toast } from "../stores/toast.js";

const props = defineProps({ name: String, site: String, label: String, candidates: { type: Array, default: () => [] },
  canSkip: { type: Boolean, default: true }, results: { type: Array, default: null }, query: { type: String, default: "" } });
const emit = defineEmits(["done"]);
const q = ref(props.query || props.name);
const results = ref(props.results);
watch(() => props.results, (r) => { if (r) { results.value = r; q.value = props.query || q.value; } });
const busy = ref("");
const list = computed(() => results.value || props.candidates);

// 3.17.1: a bigger photo while the pointer is on a candidate's photo (held down on phones).
const peek = ref(null);   // { src, style }
const PEEK_W = 288, PEEK_H = 432, GAP = 12;
function showPeek(e, c) {
  if (!c.image) return;
  const r = e.currentTarget.getBoundingClientRect();
  const vw = window.innerWidth, vh = window.innerHeight;
  const w = Math.min(PEEK_W, vw - 2 * GAP), h = Math.min(PEEK_H, vh - 2 * GAP);
  let left = r.right + GAP;
  if (left + w > vw - GAP) left = r.left - w - GAP;                 // no room on the right: on the left
  if (left < GAP) left = Math.max(GAP, Math.min(vw - w - GAP, r.left + r.width / 2 - w / 2));   // phones: over it
  const top = Math.max(GAP, Math.min(vh - h - GAP, r.top + r.height / 2 - h / 2));
  peek.value = { src: c.image, style: { left: `${left}px`, top: `${top}px`, width: `${w}px`, height: `${h}px` } };
}
function hidePeek() { peek.value = null; }
function onEnter(e, c) { if (e.pointerType === "mouse") showPeek(e, c); }
function onDown(e, c) { if (e.pointerType !== "mouse") showPeek(e, c); }
window.addEventListener("scroll", hidePeek, true);
onBeforeUnmount(() => window.removeEventListener("scroll", hidePeek, true));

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
    <form class="search" @submit.prevent="search">
      <input v-model="q" class="input" maxlength="100" :placeholder="$t('Search {site}', { site: label })" :aria-label="$t('Search {site}', { site: label })">
      <button class="btn btn-sm" :disabled="!!busy || !q.trim()">{{ busy === "search" ? $t("Searching…") : $t("Search") }}</button>
      <button v-if="canSkip" type="button" class="btn btn-ghost btn-sm" :disabled="!!busy" :title="$t('No {site} profile for this name: leave it alone there', { site: label })"
              @click="skip">{{ $t("Not on {site}", { site: label }) }}</button>
    </form>
    <ul v-if="list.length" class="cands">
      <li v-for="c in list" :key="c.id">
        <img v-if="c.image" :src="c.image" alt="" loading="lazy" referrerpolicy="no-referrer" class="thumb"
             @pointerenter="onEnter($event, c)" @pointerdown="onDown($event, c)" @pointerleave="hidePeek" @pointerup="hidePeek"
             @pointercancel="hidePeek" @contextmenu.prevent>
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
    <Teleport to="body">
      <div v-if="peek" class="site-peek" :style="peek.style" aria-hidden="true">
        <img :src="peek.src" alt="" referrerpolicy="no-referrer">
      </div>
    </Teleport>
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
.thumb { cursor: zoom-in; -webkit-touch-callout: none; user-select: none; -webkit-user-drag: none; }
.site-peek { position: fixed; z-index: 150; pointer-events: none; display: grid; place-items: center; padding: 0.375rem;
  background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius); box-shadow: 0 12px 32px rgb(0 0 0 / 0.4); }
.site-peek img { max-width: 100%; max-height: 100%; object-fit: contain; border-radius: calc(var(--radius) - 2px); display: block; }
</style>
