<script setup>
// Server Settings -> Radar (4.0.0, settings.radar): new PMVHaven videos with the users'
// favourite performers. When it runs: the Scheduler job "Radar: new videos with favourite performers".
import { t } from "../../lib/i18n.js";
import { ref, watch } from "vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";

const props = defineProps({ settings: Object });
const emit = defineEmits(["saved"]);
const cfg = ref(null);
const busy = ref(false);
watch(() => props.settings?.radar, (r) => { if (r) cfg.value = { ...r }; }, { immediate: true });
async function save() {
  busy.value = true;
  try {
    await api("/api/settings/radar", { method: "POST", body: cfg.value });
    toast(t("Saved"), { type: "success" });
    emit("saved");
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = false; }
}
</script>

<template>
  <section v-if="cfg" class="card panel">
    <h2>{{ $t("Radar") }}</h2>
    <p class="help-text">{{ $t("The Radar page lists new PMVHaven videos with each user's favourite performers (♥ on a performer's page). A Scheduler job looks them up on PMVHaven's public API once a day (when: Management → Scheduler → \"Radar: new videos with favourite performers\"); your PMVHaven API key and the proxy are used when they're set. Videos play straight from PMVHaven — nothing is downloaded until someone adds one to the library.") }}</p>
    <div class="form-row">
      <span class="label">{{ $t("Radar") }}</span>
      <label class="switch"><input v-model="cfg.enabled" type="checkbox">{{ $t("Look for new videos") }}</label>
    </div>
    <div class="form-row">
      <label class="label" for="radar-days">{{ $t("New means") }}<small>{{ $t("1–30 days") }}</small></label>
      <div class="inline-input"><input id="radar-days" v-model.number="cfg.days" type="number" min="1" max="30" class="input input-num"><span>{{ $t("days old or newer") }}</span></div>
    </div>
    <div class="form-row">
      <label class="label" for="radar-keep">{{ $t("Forget them after") }}<small>{{ $t("1–90 days; what's forgotten is found again while it's still new") }}</small></label>
      <div class="inline-input"><input id="radar-keep" v-model.number="cfg.keep_days" type="number" min="1" max="90" class="input input-num"><span>{{ $t("days") }}</span></div>
    </div>
    <div class="form-row">
      <label class="label" for="radar-pages">{{ $t("Search pages per performer") }}<small>{{ $t("1–5, up to 100 videos each; more only while they're still new") }}</small></label>
      <input id="radar-pages" v-model.number="cfg.pages_per_performer" type="number" min="1" max="5" class="input input-num">
    </div>
    <div class="form-row">
      <label class="label" for="radar-max">{{ $t("Performers per run") }}<small>{{ $t("All users' favourites together, at most (1–2000). Each one is one or more requests to PMVHaven.") }}</small></label>
      <input id="radar-max" v-model.number="cfg.max_performers" type="number" min="1" max="2000" class="input input-num">
    </div>
    <div class="form-row">
      <span class="label">{{ $t("Other names") }}</span>
      <label class="switch"><input v-model="cfg.other_names" type="checkbox">{{ $t("Also look up the other names a favourite was saved under (up to 3)") }}</label>
    </div>
    <div class="form-row">
      <label class="label" for="radar-min">{{ $t("Shortest video") }}<small>{{ $t("0 = any length") }}</small></label>
      <div class="inline-input"><input id="radar-min" v-model.number="cfg.min_minutes" type="number" min="0" max="120" class="input input-num"><span>{{ $t("minutes") }}</span></div>
    </div>
    <div class="form-row">
      <label class="label" for="radar-lib">{{ $t("Videos already in the library") }}</label>
      <select id="radar-lib" v-model="cfg.in_library" class="input">
        <option value="mark">{{ $t("Show them greyed out, opening in the library") }}</option>
        <option value="hide">{{ $t("Leave them out") }}</option>
      </select>
    </div>
    <div class="form-row">
      <label class="label" for="radar-quality">{{ $t("Start playing at") }}</label>
      <select id="radar-quality" v-model="cfg.start_quality" class="input">
        <option value="auto">{{ $t("Automatic (by the connection)") }}</option>
        <option value="highest">{{ $t("The highest quality") }}</option>
        <option value="lowest">{{ $t("The lowest quality (saves data)") }}</option>
      </select>
    </div>
    <div class="form-row">
      <span class="label">{{ $t("Thumbnails and previews") }}</span>
      <label class="switch"><input v-model="cfg.save_media" type="checkbox">{{ $t("Keep them here, so the page doesn't load them from PMVHaven every time (deleted once a video is downloaded or forgotten)") }}</label>
    </div>
    <div class="form-row">
      <span class="label">{{ $t("Notifications") }}</span>
      <label class="switch"><input v-model="cfg.notify" type="checkbox">{{ $t("Tell each user when new videos of their favourites are found") }}</label>
    </div>
    <div class="form-actions"><button class="btn btn-primary btn-sm" :disabled="busy" @click="save">{{ $t("Save") }}</button></div>
  </section>
</template>
