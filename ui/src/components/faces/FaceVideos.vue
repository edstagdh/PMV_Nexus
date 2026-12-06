<script setup>
// Performer page (3.12.0; 3.13.0): an approved face match now adds the performer to the video, so
// those videos are in the list below like any other. Here: how many videos wait for you on the
// Faces page with this performer's face possibly in them (people who manage performers).
// 3.15.0: and how many faces of theirs Faces compares with (their photos, the sites' other photos).
// 3.17.5: "Leave out of Faces" -- for a performer whose face is hidden or changed in their photos.
import { ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { api, qs } from "../../lib/api.js";
import { hasPermission } from "../../stores/session.js";
import { toast } from "../../stores/toast.js";
import { t } from "../../lib/i18n.js";

const props = defineProps({ name: String });
const info = ref(null);
watch(() => props.name, async (name) => {
  if (!hasPermission("performers.manage")) return;
  const d = await api(`/api/performers/faces?${qs({ name })}`).catch(() => null);
  if (name === props.name) info.value = d;
}, { immediate: true });

const busy = ref(false);
async function setLeftOut(on) {
  busy.value = true;
  try {
    const d = await api("/api/performers/faces/left-out", { method: "POST", body: { name: props.name, on } });
    if (d && props.name) info.value = d;
    toast(on ? t("Left out of Faces") : t("Faces looks for them again"), { type: "success" });
  } catch (err) {
    toast(err.message || t("Could not save"), { type: "error" });
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <p v-if="info?.waiting" class="fv muted small">
    {{ $tn("Their face may be in {n} more video, waiting for you:", "Their face may be in {n} more videos, waiting for you:", info.waiting) }}
    <RouterLink :to="{ name: 'portal', params: { tab: 'faces' }, query: { performer: info.performer_id } }">{{ $t("check them on the Faces page") }}</RouterLink>
  </p>
  <p v-if="info?.refs && (info.refs.photos || info.refs.site)" class="fv muted small">
    {{ $t("Faces compares videos with {photos} of their photos and {site} faces learnt from the sites' other photos.", { photos: info.refs.photos, site: info.refs.site }) }}
  </p>
  <p v-if="info?.enabled && info.left_out === 'gender'" class="fv muted small">
    {{ $t("Faces doesn't look for their face (their gender isn't chosen in the Faces settings).") }}
  </p>
  <p v-else-if="info?.enabled && info.performer_id" class="fv muted small">
    <label class="lo"><input type="checkbox" :checked="info.left_out === 'you'" :disabled="busy" @change="setLeftOut($event.target.checked)">
      {{ $t("Leave out of Faces (their face is hidden or changed in their photos; what Faces kept for them is removed)") }}</label>
  </p>
</template>

<style scoped>
.fv { margin: 0; font-size: 0.85rem; }
.lo { display: inline-flex; align-items: center; gap: 0.35rem; cursor: pointer; }
</style>
