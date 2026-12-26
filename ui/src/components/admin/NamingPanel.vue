<script setup>
// Management -> Maintenance -> File names (4.3.0, backend/library_mixins/naming.py): how many
// videos aren't named by the pattern (Server Settings -> Download -> File names), a few examples,
// and one job renaming them (on Tasks, stoppable; not alongside other jobs that change files).
import { t, formatNumber } from "../../lib/i18n.js";
import { ref, onMounted, onBeforeUnmount } from "vue";
import Icon from "../Icon.vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import { askConfirm } from "../../stores/confirm.js";

const info = ref(null);
const busy = ref(false);
async function load() { try { info.value = await api("/api/maintenance/naming"); } catch { /* shown as "…" */ } }
async function start() {
  const ok = await askConfirm(t("{n} videos get new file names, with their thumbnails, previews and details files. Nothing is re-encoded or moved to another folder; a video playing at that moment stops briefly. Other programs that know these files by their old names won't find them. It can be stopped on Tasks.", { n: formatNumber(info.value.to_rename) }),
    { title: t("Rename the files?"), ok: t("Rename them") });
  if (!ok) return;
  busy.value = true;
  try {
    await api("/api/maintenance/naming", { method: "POST" });
    toast(t("Renaming files — follow it on Tasks"), { type: "success" });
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
        <h2>{{ $t("File names") }}</h2>
        <p class="muted small">{{ $t("Renames the videos already in the library to the naming pattern (Server Settings → Download → File names). New downloads and uploads are named by it already.") }}</p>
        <p v-if="info" class="small"><span class="muted">{{ $t("Pattern:") }}</span> <span class="mono">{{ info.saved }}</span>
          · {{ info.to_rename ? $tn("1 video to rename", "{n} videos to rename", info.to_rename, { n: formatNumber(info.to_rename) }) : $t("Every video is named by it.") }}
          <span v-if="info.running" class="pill pill-accent">{{ $t("renaming now") }}</span></p>
        <ul v-if="info?.examples?.length" class="ex small">
          <li v-for="e in info.examples" :key="e.from"><span class="mono muted">{{ e.from }}</span><br>→ <span class="mono">{{ e.to }}</span></li>
        </ul>
      </div>
      <button class="btn btn-sm" :disabled="busy || !info || !info.to_rename || info.running" @click="start">
        <Icon name="edit" />{{ $t("Rename to the pattern") }}</button>
    </div>
  </section>
</template>

<style scoped>
.ex { list-style: none; margin: 0.4rem 0 0; padding: 0; display: grid; gap: 0.3rem; }
.mono { font-family: var(--font-mono, monospace); word-break: break-all; }
</style>
