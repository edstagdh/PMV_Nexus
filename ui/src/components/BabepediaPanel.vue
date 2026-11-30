<script setup>
// 3.15.0: a performer's Babepedia page (Babepedia has no API: the app reads that public page and
// its galleries for photos -- see backend/babepedia.py). Linked by hand here, or by itself when
// ThePornDB / FansDB / StashDB list the page. POST /api/performers/babepedia/link | unlink | read.
import { t } from "../lib/i18n.js";
import { ref, computed } from "vue";
import Icon from "./Icon.vue";
import { api } from "../lib/api.js";
import { toast } from "../stores/toast.js";
import { askConfirm } from "../stores/confirm.js";

const props = defineProps({ name: String, info: Object, found: String });   // found (3.15.1): a page the other sites list
const emit = defineEmits(["changed"]);
const url = ref("");
const busy = ref("");
const valid = computed(() => /^https?:\/\/(www\.)?babepedia\.com\/babe\/[^/?#\s]+\/?$/i.test(url.value.trim()));
const when = (ts) => (ts ? new Date(ts * 1000).toLocaleString() : "");

async function link(address) {
  busy.value = "link";
  try {
    await api("/api/performers/babepedia/link", { method: "POST", body: { name: props.name, url: (address || url.value).trim() } });
    toast(t("Linked to Babepedia — reading the page…"), { type: "success" });
    url.value = "";
    emit("changed");
  } catch (err) { toast(err.message || t("Could not link"), { type: "error" }); }
  finally { busy.value = ""; }
}
async function read() {
  busy.value = "read";
  try {
    const r = await api("/api/performers/babepedia/read", { method: "POST", body: { name: props.name } });
    if (r.status === "ok") toast(t("Babepedia page read"), { type: "success" });
    else toast(r.babepedia?.note || t("That didn't work"), { type: "error" });
    emit("changed");
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}
async function unlink() {
  if (!(await askConfirm(t("Unlink {name} from Babepedia? The photos it added next to the other sites' go with the link.", { name: props.name }), { ok: t("Unlink") }))) return;
  busy.value = "unlink";
  try { await api("/api/performers/babepedia/unlink", { method: "POST", body: { name: props.name } }); emit("changed"); }
  catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}
</script>

<template>
  <section class="card panel bp">
    <h3 class="sub">Babepedia</h3>  <!-- i18n-ignore: the site's name -->
    <template v-if="info">
      <div class="row">
        <a :href="info.url" target="_blank" rel="noopener noreferrer nofollow" class="slug">{{ info.slug.replace(/_/g, " ") }}<Icon name="external" :size="13" /></a>
        <button class="btn btn-ghost btn-sm" :disabled="!!busy" @click="read">{{ busy === "read" ? $t("Reading…") : $t("Read again") }}</button>
        <button class="btn btn-ghost btn-sm" :disabled="!!busy" @click="unlink">{{ $t("Unlink") }}</button>
      </div>
      <p v-if="info.status === 'ok'" class="muted small">{{ $t("{n} photos, {g} galleries — read {when}", { n: info.photos, g: info.galleries, when: when(info.checked_at) }) }}</p>
      <p v-else-if="info.status === 'new'" class="muted small">{{ $t("Not read yet — it's read in the background.") }}</p>
      <p v-else class="note small" role="status">{{ info.note }}<template v-if="info.checked_at"> ({{ when(info.checked_at) }})</template>{{ " " + $t("It's tried again later.") }}</p>
    </template>
    <template v-else>
      <p class="muted small">{{ $t("Paste their Babepedia page to use its photos (for faces, and to fill up to 10 photos after the other sites). Only that page and its galleries are read.") }}</p>
      <p v-if="found" class="row small found">
        <span>{{ $t("The other sites list this page:") }}</span>
        <a :href="found" target="_blank" rel="noopener noreferrer nofollow">{{ found }}</a>
        <button class="btn btn-sm btn-primary" :disabled="!!busy" @click="link(found)">{{ $t("Link it") }}</button>
      </p>
      <form class="row" @submit.prevent="link()">
        <input v-model="url" class="input" type="url" inputmode="url" maxlength="500" placeholder="https://www.babepedia.com/babe/…" :aria-label="$t('Babepedia page')">  <!-- i18n-ignore: an address -->
        <button class="btn btn-sm btn-primary" :disabled="!!busy || !valid">{{ busy === "link" ? $t("Linking…") : $t("Link") }}</button>
      </form>
    </template>
  </section>
</template>

<style scoped>
.bp { display: flex; flex-direction: column; gap: 0.5rem; }
.row { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.row .input { flex: 1; min-width: 12rem; }
.slug { display: inline-flex; align-items: center; gap: 0.3rem; font-weight: 600; }
.small { font-size: 0.8rem; margin: 0; }
.note { color: var(--warning); }
.found a { overflow-wrap: anywhere; }
</style>
