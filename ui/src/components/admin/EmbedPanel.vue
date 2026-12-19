<script setup>
// Management -> Maintenance -> Details in the video files (4.0.0, library_mixins/embed_meta.py):
// how many files carry their video's current details, and one job writing them into the rest.
import { t } from "../../lib/i18n.js";
import { ref, onMounted, onBeforeUnmount } from "vue";
import Icon from "../Icon.vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import { askConfirm } from "../../stores/confirm.js";

const info = ref(null);
const busy = ref(false);
async function load() { try { info.value = await api("/api/maintenance/embed"); } catch { /* shown as "…" */ } }
async function start() {
  const ok = await askConfirm(t("Each of the {n} files is copied once with its details written in (nothing is re-encoded), then put in place of the old one. It needs free space for one copy of the biggest file, and a video playing at that moment stops briefly. It can be stopped on Tasks.", { n: info.value.due }),
    { title: t("Write details into the video files?"), ok: t("Write them") });
  if (!ok) return;
  busy.value = true;
  try {
    await api("/api/maintenance/embed", { method: "POST" });
    toast(t("Writing details into the video files — follow it on Tasks"), { type: "success" });
    setTimeout(load, 1500);
  } catch (err) { toast(err.message || t("Couldn't start it"), { type: "error" }); }
  finally { busy.value = false; }
}
onMounted(load);
const timer = setInterval(() => { if (info.value?.running) load(); }, 5000);
onBeforeUnmount(() => clearInterval(timer));
</script>

<template>
  <section class="card block">
    <div class="block-head">
      <div>
        <h2>{{ $t("Details in the video files") }}</h2>
        <p class="muted small">{{ $t("Writes each video's title, performers, creators, date, tags, music, description and link into the file itself, so other players, file managers and media servers show them. Nothing is re-encoded. Which details: Server Settings → Download. New downloads and uploads get them by themselves when that's on; a file whose details you change later is written again by this (or by the Scheduler job \"Write details into the video files\").") }}</p>
        <p v-if="info" class="small">
          <Tx msg="{due} of {videos} files need it" :params="{ videos: info.videos }"><template #due><strong>{{ info.due }}</strong></template></Tx>
          <span v-if="info.running" class="pill pill-accent">{{ $t("writing now") }}</span>
          <span v-if="!info.new_videos" class="pill pill-warn">{{ $t("off for new videos") }}</span>
        </p>
      </div>
      <button class="btn btn-sm" :disabled="busy || !info || !info.due || info.running" @click="start">
        <Icon name="edit" />{{ info?.due ? $t("Write into {n} files", { n: info.due }) : $t("All up to date") }}</button>
    </div>
  </section>
</template>
