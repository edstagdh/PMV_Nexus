<script setup>
// 4.3.0: Server Settings -> PMVStash (was part of the Performers tab). Matching uses the PMVStash
// API key from Credentials; what a matched scene's details are used for (3.17.10); sending by hand
// (4.2.0 drafts, fingerprints; 4.3.0 edit suggestions); fingerprints sent by themselves (4.3.0,
// the only automatic sending). Also shown in the setup wizard (prop compact: no intro links).
import { t } from "../../lib/i18n.js";
import { ref, watch } from "vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import Tx from "../Tx.vue";

const props = defineProps({ settings: Object, compact: Boolean });
const emit = defineEmits(["saved"]);
const PREFER = [["title", t("Title")], ["description", t("Description")], ["upload_date", t("Upload date")], ["creator", t("Creator")]];
const CONTRIB_TICKS = [["description", t("The description")], ["music", t("The music list (added to the description)")],
  ["cover", t("The cover (the video's thumbnail)")], ["link", t("The PMVHaven address")], ["tags", t("The tags")],
  ["unmatched_performers", t("Performers PMVStash doesn't know (by name)")]];
const CONTRIB_HASHES = [["phash", t("Perceptual hash")], ["oshash", t("OSHash (reads 128 KB of the file)")], ["md5", t("MD5 (reads the whole file — slow for big files)")]];

const prefer = ref([]);
const contrib = ref({});
const busy = ref(false);
watch(() => props.settings, (s) => {
  prefer.value = [...(s?.pmvstash?.prefer || [])];
  contrib.value = { ...(s?.pmvstash?.contribute || {}) };
}, { immediate: true });
function togglePrefer(f, on) { prefer.value = PREFER.map(([k]) => k).filter((k) => (k === f ? on : prefer.value.includes(k))); }

async function save() {
  busy.value = true;
  try {
    await api("/api/settings/pmvstash", { method: "POST", body: { prefer: prefer.value, contribute: { ...contrib.value } } });
    toast(t("Saved"), { type: "success" });
    emit("saved");
  } catch (err) { toast(err.message || t("Could not save"), { type: "error" }); }
  finally { busy.value = false; }
}
defineExpose({ save });
</script>

<template>
  <section class="card panel">
    <p v-if="!compact" class="help-text"><Tx msg="PMVStash is the stash-box site for PMVs. Videos are matched with its scenes by their PMVHaven link and perceptual hash, with the PMVStash API key from {link1}; the daily job is in {link2}, the results in {link3}.">
      <template #link1><RouterLink :to="{ query: { tab: 'credentials' } }">{{ $t("Credentials") }}</RouterLink></template>
      <template #link2><RouterLink :to="{ name: 'portal', params: { tab: 'scheduler' } }">{{ $t("Management → Scheduler") }}</RouterLink></template>
      <template #link3><RouterLink :to="{ name: 'portal', params: { tab: 'maintenance' } }">{{ $t("Management → Maintenance → PMVStash") }}</RouterLink></template></Tx></p>
    <div class="form-row">
      <span class="label">{{ $t("PMVStash's details") }}<small>{{ $t("For videos matched with a PMVStash scene (picked by you, exact, or marked “Looks right”): use the scene's instead of PMVHaven's. Your own edits still win; an upload can choose otherwise. Videos not from PMVHaven also get the scene's cover as thumbnail, unless you picked one.") }}</small></span>
      <div class="boxes">
        <label v-for="[f, name] in PREFER" :key="f" class="switch"><input type="checkbox" :checked="prefer.includes(f)" @change="togglePrefer(f, $event.target.checked)">{{ name }}</label>
      </div>
    </div>
    <div class="form-row">
      <span class="label">{{ $t("Sending by hand") }}<small>{{ $t("By an admin, from a video's PMVStash section: Submit to PMVStash… for a video it doesn't have (also on the Not found list in Maintenance → PMVStash) — you check the whole draft, then finish it on PMVStash; Suggest an edit… for a matched scene missing details this video has — other users vote on it; and Send my fingerprints…. Uses your PMVStash account.") }}</small></span>
      <div class="boxes">
        <label class="switch"><input v-model="contrib.enabled" type="checkbox">{{ $t("Allow sending to PMVStash") }}</label>
        <template v-if="contrib.enabled">
          <span class="muted small">{{ $t("Ticked to start with in a draft's review (you can still change each one there):") }}</span>
          <label v-for="[k, name] in CONTRIB_TICKS" :key="k" class="switch"><input v-model="contrib[k]" type="checkbox">{{ name }}</label>
          <span class="muted small">{{ $t("Fingerprints:") }}</span>
          <label v-for="[k, name] in CONTRIB_HASHES" :key="k" class="switch"><input v-model="contrib[k]" type="checkbox">{{ name }}</label>
          <label class="inline-input small">{{ $t("After sending a draft or an edit") }}
            <select v-model="contrib.open_draft" class="select select-sm">
              <option value="tab">{{ $t("Open it on PMVStash in a new tab") }}</option>
              <option value="link">{{ $t("Only show its link") }}</option>
            </select></label>
        </template>
      </div>
    </div>
    <div class="form-row">
      <span class="label">{{ $t("Fingerprints by themselves") }}<small>{{ $t("After each matching run, a video matched for sure (picked by you, exact, or marked “Looks right”) sends its perceptual hash and OSHash to its scene, once. Nothing else is ever sent by itself: no drafts, no edits, no MD5.") }}</small></span>
      <label class="switch"><input v-model="contrib.auto_fingerprints" type="checkbox">{{ $t("Send fingerprints of sure matches by themselves") }}</label>
    </div>
    <div class="form-actions"><button class="btn btn-primary btn-sm" :disabled="busy" @click="save">{{ $t("Save") }}</button></div>
  </section>
</template>

<style scoped>
.boxes { display: flex; flex-direction: column; gap: 0.4rem; }
.small { font-size: 0.8rem; }
</style>
