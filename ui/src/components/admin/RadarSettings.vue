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
    <p class="help-text">{{ $t("The Radar page lists new PMVHaven videos with each user's favourite performers (♥ on a performer's page). A Scheduler job reads PMVHaven's newest uploads through its public API once a day and picks out those with favourites (when: Management → Scheduler → \"Radar: new videos with favourite performers\"); your PMVHaven API key and the proxy are used when they're set. Videos play straight from PMVHaven — nothing is downloaded until someone adds one to the library.") }}</p>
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
      <label class="label" for="radar-pages">{{ $t("Pages per look") }}<small>{{ $t("1–500, 100 uploads each. A look reads PMVHaven's newest uploads until they're older than the days above (the first look the whole window, then only what's new since the last one); this stops it earlier.") }}</small></label>
      <input id="radar-pages" v-model.number="cfg.max_pages" type="number" min="1" max="500" class="input input-num">
    </div>
    <div class="form-row">
      <span class="label">{{ $t("Other names") }}</span>
      <label class="switch"><input v-model="cfg.other_names" type="checkbox">{{ $t("Also match a favourite's other names: the aliases of the performer profile they're linked to") }}</label>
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
      <label class="label" for="radar-via">{{ $t("Play videos") }}<small>{{ $t("PMVHaven's storage may not let a browser on this app's address in; through this server always works, but the video passes through it.") }}</small></label>
      <select id="radar-via" v-model="cfg.play_via" class="input">
        <option value="auto">{{ $t("From PMVHaven, through this server when needed") }}</option>
        <option value="direct">{{ $t("Only straight from PMVHaven") }}</option>
        <option value="app">{{ $t("Always through this server") }}</option>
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
