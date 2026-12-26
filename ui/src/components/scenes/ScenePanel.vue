<script setup>
// Video page -> "PMVStash" (3.17.7, backend/library_mixins/scene_matching.py): the scene this
// video is matched with (by its PMVHaven link, its perceptual hash or by hand), what wasn't exact
// ("Looks right" / "Undo"), the scenes to pick from, and a search by title (closest length first)
// or a pasted scene address. Changing it needs videos.edit; everyone else sees the match only.
import { t, tn } from "../../lib/i18n.js";
import { ref, computed, watch, onBeforeUnmount } from "vue";
import Icon from "../Icon.vue";
import { api, qs } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import { hasPermission, isAdmin } from "../../stores/session.js";
import { askConfirm } from "../../stores/confirm.js";
import SceneDraftDialog from "./SceneDraftDialog.vue";
import SceneEditDialog from "./SceneEditDialog.vue";
import { onLibraryChange } from "../../stores/live.js";
import { formatDuration, formatDateTime } from "../../lib/format.js";

const props = defineProps({ id: String, title: String });
const data = ref(null);
const results = ref(null);
const q = ref("");
const busy = ref("");
const canEdit = hasPermission("videos.edit");
// 4.2.0: sending to PMVStash, by hand (admins, when switched on in Server Settings)
const canSend = computed(() => isAdmin() && data.value?.contribute);
const drafting = ref(false);
const editing = ref(false);   // 4.3.0: an edit suggestion for the matched scene
async function sendFingerprints() {
  const fp = data.value.fp_defaults || {};
  const which = [fp.phash && t("perceptual hash"), fp.oshash && "OSHash", fp.md5 && "MD5"].filter(Boolean).join(", ");   // i18n-ignore: names
  if (!which) { toast(t("No fingerprint is ticked in Server Settings → PMVStash → Sending"), { type: "error" }); return; }
  if (!(await askConfirm(t("Send this video's fingerprints ({which}) and its length to its PMVStash scene, from your PMVStash account?", { which }), { ok: t("Send") }))) return;
  busy.value = "fp";
  try {
    const r = await api(`/api/library/${encodeURIComponent(props.id)}/scene/fingerprints`, { method: "POST", body: fp });
    toast(tn("1 fingerprint sent", "{n} fingerprints sent", r.sent.length), { type: "success" });
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}
const SITE = "PMVStash";   // i18n-ignore: site name
const BY = { link: t("its PMVHaven link"), phash: t("its perceptual hash"), manual: t("you") };

async function load() {
  const id = props.id;
  const d = await api(`/api/library/${encodeURIComponent(id)}/scene`).catch(() => null);
  if (id === props.id) data.value = d;
}
watch(() => props.id, () => { results.value = null; q.value = props.title || ""; load(); }, { immediate: true });
const stop = onLibraryChange((c) => { if (!c || c.includes(props.id)) load(); });
onBeforeUnmount(stop);

const visible = computed(() => data.value && (data.value.status === "linked" || (canEdit && data.value.configured)));
const scene = computed(() => data.value?.scene);
const lengthText = (diff) => (diff == null ? "" : diff <= 1 ? t("same length") : t("length differs by {s} s", { s: diff }));
const hashText = (d) => (d == null ? "" : d === 0 ? t("same hash") : t("hash differs by {n} bits", { n: d }));
const facts = (s) => [s.studio, s.date, s.duration ? formatDuration(s.duration) : "", hashText(s.distance), lengthText(s.duration_diff)].filter(Boolean).join(" · ");
const stateLine = computed(() => {
  const d = data.value;
  if (!d) return "";
  if (d.status === "none") return t("Not found on PMVStash (looked {time}).", { time: formatDateTime(d.checked_at) });
  if (d.status === "unlinked") return t("Match undone — left alone by the automatic matching. Pick a scene below to match it again.");
  if (d.status === "review") return t("More than one scene could be this video, or its link and hash disagree: pick the right one.");
  if (d.status === "unchecked") return t("Not looked up yet.");
  return "";
});

async function post(path, body) {
  return api(`/api/library/${encodeURIComponent(props.id)}/scene/${path}`, { method: "POST", body: body || {} });
}
async function run(key, fn, ok) {
  busy.value = key;
  try { data.value = await fn(); if (ok) toast(ok, { type: "success" }); }
  catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}
const lookUp = () => run("match", () => post("match"), null);
const confirm = () => run("confirm", () => post("confirm"), t("Marked as right"));
const undo = () => run("undo", () => post("unlink"), t("Match undone: its tags and performers were taken off"));
async function pick(s) {
  await run(s.id, () => post("link", { scene: s.id }), t("Matched with “{title}”", { title: s.title || s.id }));
  results.value = null;
}
async function search() {
  busy.value = "search";
  try { results.value = (await api(`/api/library/${encodeURIComponent(props.id)}/scene/search?${qs({ q: q.value.trim() })}`)).results; }
  catch (err) { toast(err.message || t("Search failed"), { type: "error" }); }
  finally { busy.value = ""; }
}
</script>

<template>
  <details v-if="visible" class="card stash" :open="data.status === 'review' || data.inexact">
    <summary><h3>{{ SITE }} <span v-if="data.status === 'linked'" class="muted small">✓</span>
      <span v-else-if="data.status === 'review'" class="muted small">({{ $t("to review") }})</span></h3></summary>

    <div v-if="scene" class="scene">
      <img v-if="scene.image" :src="scene.image" alt="" loading="lazy" referrerpolicy="no-referrer">
      <div class="info">
        <a v-if="scene.url" :href="scene.url" target="_blank" rel="noopener noreferrer" class="title">{{ scene.title || scene.id }} <Icon name="external" :size="12" /></a>
        <strong v-else>{{ scene.title || scene.id }}</strong>
        <span class="muted small">{{ facts({ ...scene, distance: data.distance, duration_diff: data.duration_diff }) }}</span>
        <span class="muted small">{{ $t("Matched by {how}", { how: BY[data.matched_by] || data.matched_by }) }}<template v-if="data.confirmed && data.matched_by !== 'manual'"> · {{ $t("checked") }}</template></span>
      </div>
    </div>
    <p v-if="data.inexact" class="warn small">{{ $t("Not an exact match — check that it's the same video.") }}</p>
    <p v-if="data.added?.tags?.length || data.added?.performers?.length" class="muted small">
      {{ $t("Added from PMVStash: {list}", { list: [...data.added.performers, ...data.added.tags.map((x) => '#' + x)].join(", ") }) }}</p>
    <p v-if="data.removed_tags?.length" class="muted small">{{ $t("Removed by you, not added again: {list}", { list: data.removed_tags.map((x) => '#' + x).join(", ") }) }}</p>
    <div v-if="canEdit && data.status === 'linked'" class="row">
      <button v-if="data.inexact" class="btn btn-sm btn-primary" :disabled="!!busy" @click="confirm">{{ $t("Looks right") }}</button>
      <button class="btn btn-sm" :disabled="!!busy" :title="$t('Takes its tags and performers off; this scene is never matched with the video again')" @click="undo">{{ $t("Undo match") }}</button>
      <button v-if="canSend" class="btn btn-ghost btn-sm" :disabled="!!busy" :title="$t('Adds your file to the scene on PMVStash, so others with the same file can match it')" @click="sendFingerprints">
        {{ busy === "fp" ? $t("Sending…") : $t("Send my fingerprints…") }}</button>
      <button v-if="canSend" class="btn btn-ghost btn-sm" :disabled="!!busy" :title="$t('Suggest what this video has that the scene is missing — other PMVStash users vote on it')" @click="editing = true">
        <Icon name="edit" :size="14" />{{ $t("Suggest an edit…") }}</button>
    </div>
    <p v-if="data.status === 'linked' && data.fingerprints" class="muted small">{{ $t("Fingerprints sent {time} ({which}).", { time: formatDateTime(data.fingerprints.at), which: data.fingerprints.algorithms.join(", ") }) }}</p>
    <p v-if="data.status === 'linked' && data.edit" class="muted small">{{ $t("Edit suggested {time} by {name}.", { time: formatDateTime(data.edit.at), name: data.edit.by }) }}
      <a :href="data.edit.url" target="_blank" rel="noopener noreferrer">{{ $t("Open it on {site}", { site: SITE }) }} <Icon name="external" :size="11" /></a></p>

    <p v-if="stateLine" class="muted small">{{ stateLine }}</p>
    <template v-if="canEdit && data.configured">
      <ul v-if="data.status === 'review' && data.candidates.length" class="cands">
        <li v-for="c in data.candidates" :key="c.id">
          <img v-if="c.image" :src="c.image" alt="" loading="lazy" referrerpolicy="no-referrer">
          <span class="info"><strong>{{ c.title || c.id }}</strong><span class="muted small">{{ facts(c) }}</span></span>
          <a v-if="c.url" :href="c.url" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-icon btn-sm" :title="$t('Open on {site}', { site: SITE })"><Icon name="external" :size="14" /></a>
          <button class="btn btn-sm btn-primary" :disabled="!!busy" @click="pick(c)">{{ busy === c.id ? $t("Linking…") : $t("This is the one") }}</button>
        </li>
      </ul>
      <div v-if="data.status === 'review'" class="row"><button class="btn btn-sm" :disabled="!!busy" @click="undo">{{ $t("None of these") }}</button></div>
      <div v-if="data.status !== 'linked'" class="row">
        <button class="btn btn-sm" :disabled="!!busy" :title="$t('By its PMVHaven link and perceptual hash')" @click="lookUp">{{ busy === "match" ? $t("Looking…") : $t("Look up now") }}</button>
        <button v-if="canSend" class="btn btn-sm" :disabled="!!busy" :title="$t('Make a new scene on PMVStash from this video — you check the draft first, and finish it on PMVStash')" @click="drafting = true">
          <Icon name="upload" :size="14" />{{ $t("Submit to {site}…", { site: SITE }) }}</button>
      </div>
      <p v-if="data.draft && data.status !== 'linked'" class="muted small">{{ $t("Draft sent {time} by {name}.", { time: formatDateTime(data.draft.at), name: data.draft.by }) }}
        <a :href="data.draft.url" target="_blank" rel="noopener noreferrer">{{ $t("Open it on {site}", { site: SITE }) }} <Icon name="external" :size="11" /></a></p>
      <details class="find" :open="data.status !== 'linked' && data.status !== 'review'">
        <summary class="small">{{ data.status === "linked" ? $t("Wrong scene? Find another") : $t("Find by title or scene address") }}</summary>
        <form class="search" @submit.prevent="search">
          <input v-model="q" class="input" maxlength="300" :placeholder="$t('Title, or a PMVStash scene address')" :aria-label="$t('Search {site}', { site: SITE })">
          <button class="btn btn-sm" :disabled="!!busy || !q.trim()">{{ busy === "search" ? $t("Searching…") : $t("Search") }}</button>
        </form>
        <p v-if="data.duration" class="muted small">{{ $t("This video: {length} — closest length first.", { length: formatDuration(data.duration) }) }}</p>
        <ul v-if="results?.length" class="cands">
          <li v-for="c in results" :key="c.id">
            <img v-if="c.image" :src="c.image" alt="" loading="lazy" referrerpolicy="no-referrer">
            <span class="info"><strong>{{ c.title || c.id }}</strong><span class="muted small">{{ facts(c) }}</span></span>
            <a v-if="c.url" :href="c.url" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-icon btn-sm" :title="$t('Open on {site}', { site: SITE })"><Icon name="external" :size="14" /></a>
            <button class="btn btn-sm btn-primary" :disabled="!!busy || c.id === scene?.id" @click="pick(c)">{{ busy === c.id ? $t("Linking…") : $t("This is the one") }}</button>
          </li>
        </ul>
        <p v-else-if="results" class="muted small">{{ $t("Nothing found on {site}.", { site: SITE }) }}</p>
      </details>
    </template>
    <SceneDraftDialog v-if="drafting" :id="id" :title="title" @close="drafting = false" @done="load" />
    <SceneEditDialog v-if="editing" :id="id" :title="title" @close="editing = false" @done="load" />
  </details>
</template>

<style scoped>
.stash { padding: 0.9rem 1rem; margin-top: 1rem; display: flex; flex-direction: column; gap: 0.5rem; }
.stash > summary { cursor: pointer; }
.stash h3 { margin: 0; font-size: 1rem; display: inline; }
.stash p { margin: 0.25rem 0; }
.scene { margin-top: 0.5rem; }
.scene, .cands li { display: flex; align-items: center; gap: 0.625rem; }
.scene img, .cands img { width: 6rem; aspect-ratio: 16 / 9; object-fit: cover; border-radius: var(--radius); flex-shrink: 0; background: var(--panel-2); }
.info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.15rem; font-size: 0.875rem; }
.title { font-weight: 600; }
.cands { list-style: none; margin: 0.5rem 0 0; padding: 0; display: flex; flex-direction: column; gap: 0.375rem; }
.cands li { padding: 0.375rem; border: 1px solid var(--border); border-radius: var(--radius); }
.row { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.5rem; }
.search { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.5rem; }
.search .input { flex: 1 1 12rem; height: 2.25rem; }
.small { font-size: 0.76rem; }
.warn { color: var(--warning, #d29922); margin: 0.25rem 0 0; }
.find > summary { cursor: pointer; margin-top: 0.5rem; }
@media (max-width: 40rem) { .cands li { flex-wrap: wrap; } }
</style>
