<script setup>
// 4.3.0: the file-name pattern (backend/library_mixins/naming.py): the parts to click in, and what
// a video of the library would be called -- with how many files "Rename to the pattern" would
// change. v-model: the pattern.
import { t, formatNumber } from "../../lib/i18n.js";
import { ref, watch, onBeforeUnmount } from "vue";
import { api, qs } from "../../lib/api.js";

const model = defineModel({ type: String, default: "" });
const PARTS = { creator: t("uploader"), creators: t("who made it"), date: t("upload date"), year: t("year"),
  title: t("title"), performers: t("first 3 performers"), site: t("site") };
const tok = (key) => "{" + key + "}";
const preview = ref(null);
const input = ref(null);
let timer = null;
function look() {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    try { preview.value = await api(`/api/maintenance/naming?${qs({ pattern: model.value || "" })}`); }
    catch { preview.value = null; }
  }, 300);
}
watch(model, look, { immediate: true });
onBeforeUnmount(() => clearTimeout(timer));
function insert(part) {
  const el = input.value;
  const text = tok(part);
  const v = model.value || "";
  const at = el && el.selectionStart != null ? el.selectionStart : v.length;
  model.value = v.slice(0, at) + text + v.slice(el?.selectionEnd ?? at);
  requestAnimationFrame(() => { el?.focus(); el?.setSelectionRange(at + text.length, at + text.length); });
}
</script>

<template>
  <div class="naming">
    <input ref="input" v-model="model" class="input mono" maxlength="200" :aria-label="$t('File name pattern')" spellcheck="false">
    <div class="parts">
      <button v-for="(label, key) in PARTS" :key="key" type="button" class="btn btn-ghost btn-sm" :title="label" @click="insert(key)">{{ tok(key) }}</button>
      <button v-if="preview && model !== preview.default" type="button" class="btn btn-ghost btn-sm" @click="model = preview.default">{{ $t("Default") }}</button>
    </div>
    <template v-if="preview">
      <p v-if="preview.problem" class="bad small">{{ preview.problem }}</p>
      <p v-else-if="preview.sample" class="small"><span class="muted">{{ $t("For example:") }}</span> <span class="mono">{{ preview.sample }}</span></p>
      <p v-if="!preview.problem" class="muted small">{{ preview.to_rename
        ? $tn("1 video in the library isn't named like this — Maintenance → File names renames it.", "{n} videos in the library aren't named like this — Maintenance → File names renames them.", preview.to_rename, { n: formatNumber(preview.to_rename) })
        : $t("Every video in the library is named like this.") }}</p>
    </template>
  </div>
</template>

<style scoped>
.naming { display: flex; flex-direction: column; gap: 0.4rem; min-width: 0; }
.parts { display: flex; flex-wrap: wrap; gap: 0.25rem; }
.parts .btn { font-family: var(--font-mono, monospace); font-size: 0.75rem; }
.small { font-size: 0.8rem; margin: 0; }
.mono { font-family: var(--font-mono, monospace); word-break: break-all; }
.bad { color: var(--danger, #f85149); }
</style>
