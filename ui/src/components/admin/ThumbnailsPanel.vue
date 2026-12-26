<script setup>
// Management -> Maintenance -> Thumbnails (4.3.0, backend/library_mixins/thumbnails.py): video
// thumbnails that aren't WebP yet, and one job converting them (on Tasks, stoppable).
import { t, formatNumber } from "../../lib/i18n.js";
import { ref, onMounted, onBeforeUnmount } from "vue";
import Icon from "../Icon.vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import { formatBytes } from "../../lib/format.js";

const info = ref(null);
const busy = ref(false);
async function load() { try { info.value = await api("/api/maintenance/thumbnails"); } catch { /* shown as "…" */ } }
async function start() {
  busy.value = true;
  try {
    await api("/api/maintenance/thumbnails", { method: "POST" });
    toast(t("Converting thumbnails — follow it on Tasks"), { type: "success" });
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
        <h2>{{ $t("Thumbnails") }}</h2>
        <p class="muted small">{{ $t("Video thumbnails saved as WebP take about a third of the space of a JPEG and look the same. New ones are saved that way (Server Settings → Download); this converts the older ones. A thumbnail kept for Revert stays as it is.") }}</p>
        <p v-if="info" class="small">
          <template v-if="info.to_convert">{{ $tn("1 thumbnail isn't WebP yet ({size})", "{n} thumbnails aren't WebP yet ({size})", info.to_convert, { n: formatNumber(info.to_convert), size: formatBytes(info.bytes) }) }}</template>
          <template v-else>{{ $t("Every thumbnail is WebP.") }}</template>
          <span v-if="info.running" class="pill pill-accent">{{ $t("converting now") }}</span>
          <span v-if="!info.enabled" class="pill pill-warn">{{ $t("off for new thumbnails") }}</span>
        </p>
      </div>
      <button class="btn btn-sm" :disabled="busy || !info || !info.to_convert || info.running" @click="start">
        <Icon name="image" />{{ $t("Convert to WebP") }}</button>
    </div>
  </section>
</template>
