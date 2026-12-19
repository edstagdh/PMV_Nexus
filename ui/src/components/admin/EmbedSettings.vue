<script setup>
// Server Settings -> Download -> Details in the video files (4.0.0, settings.embed).
import { t } from "../../lib/i18n.js";
import { ref, watch } from "vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";

const props = defineProps({ settings: Object });
const emit = defineEmits(["saved"]);
const FIELDS = [
  { key: "title", label: t("Title") },
  { key: "performers", label: t("Performers"), help: t("as the artist") },
  { key: "creators", label: t("Creators"), help: t("as the album artist; the uploader when no creator is known") },
  { key: "date", label: t("Upload date") },
  { key: "tags", label: t("Tags"), help: t("as the genre") },
  { key: "music", label: t("Music"), help: t("as the composer") },
  { key: "description", label: t("Description") },
  { key: "link", label: t("The video's link"), help: t("as the comment") },
];
const cfg = ref({ new_videos: true, fields: [] });
const busy = ref(false);
watch(() => props.settings?.embed, (e) => { if (e) cfg.value = { new_videos: e.new_videos, fields: [...e.fields] }; }, { immediate: true });
function toggle(key, on) {
  const set = new Set(cfg.value.fields);
  on ? set.add(key) : set.delete(key);
  cfg.value.fields = FIELDS.map((f) => f.key).filter((k) => set.has(k));
}
async function save() {
  busy.value = true;
  try {
    await api("/api/settings/embed", { method: "POST", body: cfg.value });
    toast(t("Saved"), { type: "success" });
    emit("saved");
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = false; }
}
</script>

<template>
  <section class="card panel">
    <h2>{{ $t("Details in the video files") }}</h2>
    <p class="help-text">{{ $t("The video's details are written into the file itself, so other players, file managers (Windows Explorer, Finder) and media servers show them. Nothing is re-encoded: the file is copied once with the details written in. A re-encode writes them into the new file too.") }}</p>
    <div class="form-row">
      <span class="label">{{ $t("New videos") }}</span>
      <label class="switch"><input v-model="cfg.new_videos" type="checkbox">{{ $t("Write them into new downloads and uploads") }}</label>
    </div>
    <div class="form-row">
      <span class="label">{{ $t("Which details") }}<small>{{ $t("A detail switched off is removed from the files the next time they're written.") }}</small></span>
      <div class="checks">
        <label v-for="f in FIELDS" :key="f.key" class="switch">
          <input type="checkbox" :checked="cfg.fields.includes(f.key)" @change="toggle(f.key, $event.target.checked)">
          {{ f.label }}<small v-if="f.help" class="muted"> — {{ f.help }}</small>
        </label>
      </div>
    </div>
    <p class="help-text">{{ $t("The videos already in your library: Management → Maintenance → Details in the video files (or a Scheduler job).") }}</p>
    <div class="form-actions"><button class="btn btn-primary btn-sm" :disabled="busy" @click="save">{{ $t("Save") }}</button></div>
  </section>
</template>

<style scoped>
.checks { display: grid; gap: 0.375rem; }
</style>
