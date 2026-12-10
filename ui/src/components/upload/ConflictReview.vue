<script setup>
// 3.17.0, Upload page with a PMVHaven link and your own details: the single values you typed
// differently than PMVHaven's (title, creator, upload date, description). Pick one per field
// -- or all yours / all PMVHaven's -- then the upload goes on (backend/library_mixins/upload_link.py).
import { t } from "../../lib/i18n.js";
import { ref, computed } from "vue";
import ModalDialog from "../ModalDialog.vue";

// 3.17.9: `site` -- whose details they are (PMVHaven, or PMVStash for a video only there)
const props = defineProps({ conflicts: { type: Array, required: true }, resolutions: { type: Object, default: () => ({}) },
  site: { type: String, default: "PMVHaven" } });   // i18n-ignore: site name
const emit = defineEmits(["close", "resolved"]);

const NAMES = { title: t("Title"), creator: t("Creator"), upload_date: t("Upload date"), description: t("Description") };
const picks = ref(Object.fromEntries(props.conflicts.map((c) => [c.field, props.resolutions[c.field] || ""])));
const ready = computed(() => props.conflicts.every((c) => picks.value[c.field] === "mine" || picks.value[c.field] === "site"));
function all(side) { picks.value = Object.fromEntries(props.conflicts.map((c) => [c.field, side])); }
</script>

<template>
  <ModalDialog :title="$t('Your details differ from {site}’s', { site })" width="min(52rem, 94vw)" @close="emit('close')">
    <p class="muted intro">{{ $t("Choose which one to keep for each. What you keep instead of {site}’s stays when the video is synced or repaired (description and upload date can be set back to the site’s from Edit details).", { site }) }}</p>
    <div class="all">
      <button class="btn btn-sm" type="button" @click="all('mine')">{{ $t("Use all mine") }}</button>
      <button class="btn btn-sm" type="button" @click="all('site')">{{ $t("Use all {site}’s", { site }) }}</button>
    </div>
    <fieldset v-for="c in conflicts" :key="c.field" class="conflict">
      <legend>{{ NAMES[c.field] || c.field }}</legend>
      <label class="choice" :class="{ on: picks[c.field] === 'mine' }">
        <input v-model="picks[c.field]" type="radio" :name="`c-${c.field}`" value="mine">
        <span><strong>{{ $t("Mine") }}</strong><span class="value">{{ c.mine }}</span></span>
      </label>
      <label class="choice" :class="{ on: picks[c.field] === 'site' }">
        <input v-model="picks[c.field]" type="radio" :name="`c-${c.field}`" value="site">
        <span><strong>{{ site }}</strong><span class="value">{{ c.site }}</span></span>
      </label>
    </fieldset>
    <template #footer>
      <button class="btn" type="button" @click="emit('close')">{{ $t("Back") }}</button>
      <button class="btn btn-primary" type="button" :disabled="!ready" @click="emit('resolved', { ...picks })">{{ $t("Upload with these") }}</button>
    </template>
  </ModalDialog>
</template>

<style scoped>
.intro { margin: 0 0 0.75rem; font-size: 0.84rem; }
.all { display: flex; gap: 0.375rem; flex-wrap: wrap; margin-bottom: 0.75rem; }
.conflict { border: 1px solid var(--border); border-radius: var(--radius); padding: 0.5rem 0.75rem 0.75rem; margin: 0 0 0.625rem;
  display: grid; grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); gap: 0.5rem; }
legend { font-weight: 650; font-size: 0.84rem; padding: 0 0.25rem; }
.choice { display: flex; gap: 0.5rem; align-items: flex-start; padding: 0.5rem; border: 1px solid var(--border); border-radius: var(--radius); cursor: pointer; min-width: 0; }
.choice.on { border-color: var(--accent); background: var(--accent-soft); }
.choice > span { display: flex; flex-direction: column; gap: 0.2rem; min-width: 0; font-size: 0.84rem; }
.value { white-space: pre-line; overflow-wrap: anywhere; max-height: 9rem; overflow-y: auto; color: var(--text-2); }
</style>
