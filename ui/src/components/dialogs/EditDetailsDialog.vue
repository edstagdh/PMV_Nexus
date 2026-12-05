<script setup>
// Edit a video's performers, tags, music and content flags by hand. Edited
// fields are kept when the library is synced, updated or repaired; "Use the
// site's" drops the edit again.
import { t } from "../../lib/i18n.js";
import { ref, onMounted } from "vue";
import { normalizeMetadata } from "../../lib/metadata.js";
import ModalDialog from "../ModalDialog.vue";
import TagInput from "../TagInput.vue";
import { capWords, sortNames } from "../../lib/format.js";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import { session } from "../../stores/session.js";

const props = defineProps({ item: Object, options: Object });
// Content flags only exist in the video's metadata file; loaded below.
const siteFlags = ref([]);
const emit = defineEmits(["close"]);

const FIELDS = [
  // 3.6.0: who made it -- empty: the uploader counts as the creator (placeholder says who).
  { key: "creators", label: t("Creators"), chip: "chip-creator", placeholder: t("Add a creator…") },
  { key: "performers", label: t("Performers"), chip: "chip-performer", placeholder: t("Add a performer…") },
  { key: "tags", label: t("Tags"), chip: "chip-tag", placeholder: t("Add a tag…") },
  { key: "music", label: t("Music"), chip: "chip-music", placeholder: t("Add music (Song — Artist)…") },
  { key: "flags", label: t("Content flags"), chip: "", placeholder: t("Add a flag…") },
];
const edits = props.item.user_edits || {};
// 3.17.0: single values kept from an upload with a PMVHaven link -- only "use the site's" here
const KEPT = [["description", t("Description")], ["upload_date", t("Upload date")]].filter(([k]) => k in edits);
const resetKept = ref(new Set());
function useSiteKept(k) { const r = new Set(resetKept.value); r.has(k) ? r.delete(k) : r.add(k); resetKept.value = r; }
const initial = {
  creators: [...(props.item.creators || [])],
  performers: sortNames(props.item.performers || []),
  tags: sortNames(props.item.tags || []),
  music: [...(props.item.music || [])],
  flags: [...(edits.flags ?? [])],
};
const values = ref(JSON.parse(JSON.stringify(initial)));
// Performers and tags: written like the app shows them and kept A to Z as you add them (3.3.0).
const NAMED = new Set(["performers", "tags"]);
const reset = ref(new Set());
const busy = ref(false);
const error = ref("");

onMounted(async () => {
  try {
    const meta = await api(`/api/library/${encodeURIComponent(props.item.id)}/metadata`);
    siteFlags.value = normalizeMetadata(meta)?.flags || [];
    if (!("flags" in edits)) { initial.flags = [...siteFlags.value]; values.value.flags = [...siteFlags.value]; }
  } catch { /* no metadata file: no site flags */ }
});
const isEdited = (k) => k in edits && !reset.value.has(k);
function useSite(k) {
  const r = new Set(reset.value); r.add(k); reset.value = r;
  values.value[k] = k === "flags" ? [...siteFlags.value]
    : NAMED.has(k) ? sortNames((props.item.site_values?.[k] || []).map(capWords)) : [...(props.item.site_values?.[k] || [])];
}
function onChange(k, v) {
  values.value[k] = NAMED.has(k) ? sortNames(v.map(capWords)) : v;
  if (reset.value.has(k)) { const r = new Set(reset.value); r.delete(k); reset.value = r; }
}

async function save() {
  const body = {};
  for (const { key } of FIELDS) {
    if (reset.value.has(key)) body[key] = null;
    else if (JSON.stringify(values.value[key]) !== JSON.stringify(initial[key])) body[key] = values.value[key];
  }
  for (const k of resetKept.value) body[k] = null;
  if (!Object.keys(body).length) { emit("close"); return; }
  busy.value = true;
  error.value = "";
  try {
    await api(`/api/library/${encodeURIComponent(props.item.id)}/details`, { method: "PATCH", body });
    toast(t("Details saved"), { type: "success" });
    emit("close");
  } catch (err) {
    error.value = err.message || t("Could not save");
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <ModalDialog :title="$t('Edit details')" width="min(90rem, max(80vw, 44rem))" @close="emit('close')">
    <p class="muted intro">{{ $t("Your changes are kept when the library is synced, updated or repaired. Click a box to see every existing value; whether the list stays open after a pick is set in My Settings → Video page.") }}</p>
    <div class="fields">
    <div v-for="f in FIELDS" :key="f.key" class="field-block">
      <div class="field-head">
        <span class="field-label">{{ f.label }}</span>
        <span v-if="isEdited(f.key)" class="edited">{{ $t("edited") }}</span>
        <button v-if="isEdited(f.key)" type="button" class="btn btn-ghost btn-sm" :title="$t('Drop your edit and use what PMVHaven has')"
                @click="useSite(f.key)">{{ $t("Use the site's") }}</button>
        <span v-else-if="reset.has(f.key)" class="muted small">{{ $t("will use the site's on save") }}</span>
      </div>
      <TagInput :model-value="values[f.key]" :field="f.key" :chip-class="f.chip"
                :placeholder="f.key === 'creators' && !values.creators?.length && item.creator ? $t('Same as uploader: {creator}', { creator: item.creator }) : f.placeholder"
                :keep-open="session.prefs.suggestKeepOpen" show-all inline
                @update:model-value="onChange(f.key, $event)" />
    </div>
    </div>
    <div v-for="[k, label] in KEPT" :key="k" class="kept">
      <span class="field-label">{{ label }}</span>
      <span class="edited">{{ $t("yours") }}</span>
      <span class="muted small value">{{ (edits[k] || [])[0] || "—" }}</span>
      <button type="button" class="btn btn-ghost btn-sm" @click="useSiteKept(k)">{{ resetKept.has(k) ? $t("Keep mine") : $t("Use the site's") }}</button>
      <span v-if="resetKept.has(k)" class="muted small">{{ $t("will use the site's on save") }}</span>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <template #footer>
      <button class="btn" @click="emit('close')">{{ $t("Cancel") }}</button>
      <button class="btn btn-primary" :disabled="busy" @click="save">{{ busy ? $t("Saving…") : $t("Save") }}</button>
    </template>
  </ModalDialog>
</template>

<style scoped>
.intro { margin: 0 0 0.75rem; font-size: 0.84rem; }
/* The fields side by side (as many columns as fit), each with its list under it. */
.fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(15rem, 1fr)); gap: 0.875rem 1rem; align-items: start; }
.field-block { display: flex; flex-direction: column; gap: 0.375rem; min-width: 0; }
.field-head { display: flex; align-items: center; gap: 0.5rem; min-height: 1.875rem; }
.field-label { font-weight: 650; font-size: 0.84rem; }
.edited { font-size: 0.7rem; font-weight: 700; color: var(--accent); background: var(--accent-soft); padding: 0.05rem 0.4rem; border-radius: 0.25rem; }
.small { font-size: 0.78rem; }
.error { color: var(--danger); font-size: 0.84rem; }
.kept { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.75rem; }
.kept .value { flex: 1; min-width: 10rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
</style>
