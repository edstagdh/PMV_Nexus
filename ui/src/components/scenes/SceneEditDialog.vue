<script setup>
// 4.3.0: "Suggest an edit…" for a matched scene -- by hand, admins only
// (backend/library_mixins/scene_contrib.py scene_edit_preview / scene_edit_submit). Lists what this
// video has that the scene doesn't, by PMVStash id: performers, tags, its PMVHaven address, the
// studio, date, description, title and length. What's ticked goes as one edit, which other
// PMVStash users vote on. Things PMVStash doesn't know (no id) can't go in an edit: they're shown,
// not sent.
import { t, tn } from "../../lib/i18n.js";
import { ref, computed, onMounted } from "vue";
import ModalDialog from "../ModalDialog.vue";
import Icon from "../Icon.vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import { formatDuration, formatDateTime } from "../../lib/format.js";

const props = defineProps({ id: String, title: String });
const emit = defineEmits(["close", "done"]);
const SITE = "PMVStash";   // i18n-ignore: site name

const data = ref(null);
const error = ref("");
const step = ref("loading");    // loading | form | sending | sent
const sent = ref(null);
const f = ref(null);
const LABELS = { title: t("Title"), date: t("Date"), details: t("Description"), duration: t("Length") };

onMounted(async () => {
  try {
    const d = await api(`/api/library/${encodeURIComponent(props.id)}/scene/edit`);
    data.value = d;
    f.value = {
      values: Object.fromEntries(Object.entries(d.values).map(([k, v]) => [k, { ...v, on: v.tick }])),
      studio: d.studio ? { ...d.studio, on: d.studio.tick } : null,
      performers: d.performers.map((p) => ({ ...p, on: true })),
      tags: d.tags.map((g) => ({ ...g, on: true })),
      urls: d.urls.map((u) => ({ ...u, on: !!u.site_id })),
      comment: t("Details from the PMVHaven video ({url})", { url: d.urls[0]?.url || d.scene.urls.find((u) => /pmvhaven/i.test(u)) || "PMVHaven" }),
    };
    step.value = "form";
  } catch (err) { error.value = err.message || t("That didn't work"); step.value = "form"; }
});

const show = (k, v) => (v == null || v === "" ? t("none") : k === "duration" ? formatDuration(v) : v);
const picked = computed(() => {
  const v = f.value;
  if (!v) return null;
  const body = { comment: v.comment.trim() };
  for (const [k, x] of Object.entries(v.values)) if (x.on) body[k] = x.video;
  if (v.studio?.on) body.studio_id = v.studio.id;
  body.performers = v.performers.filter((p) => p.on).map((p) => ({ id: p.id }));
  body.tag_ids = v.tags.filter((g) => g.on).map((g) => g.id);
  body.urls = v.urls.filter((u) => u.on && u.site_id).map((u) => ({ url: u.url, site_id: u.site_id }));
  return body;
});
const count = computed(() => {
  const b = picked.value;
  if (!b) return 0;
  return Object.keys(LABELS).filter((k) => k in b).length + (b.studio_id ? 1 : 0) + b.performers.length + b.tag_ids.length + b.urls.length;
});
const nothingToSuggest = computed(() => data.value && !Object.keys(data.value.values).length && !data.value.studio
  && !data.value.performers.length && !data.value.tags.length && !data.value.urls.length);

async function send() {
  const openTab = data.value.open === "tab";
  const win = openTab ? window.open("about:blank", "_blank") : null;   // opened while it's still the click
  step.value = "sending";
  try {
    const r = await api(`/api/library/${encodeURIComponent(props.id)}/scene/edit`, { method: "POST", body: picked.value });
    sent.value = r;
    if (win) { try { win.opener = null; win.location.href = r.url; } catch { /* the link below still works */ } }
    step.value = "sent";
    emit("done");
  } catch (err) {
    win?.close();
    toast(err.message || t("PMVStash didn't take the edit"), { type: "error" });
    step.value = "form";
  }
}
</script>

<template>
  <ModalDialog :title="$t('Suggest an edit on {site}', { site: SITE })" width="44rem" @close="emit('close')">
    <p class="muted small vt">{{ title }}</p>
    <p v-if="error" class="error-text">{{ error }}</p>
    <div v-if="step === 'loading'" class="center muted"><span class="spinner" />{{ $t("Comparing this video with its {site} scene…", { site: SITE }) }}</div>

    <form v-else-if="(step === 'form' || step === 'sending') && f" id="edit-form" class="form" @submit.prevent="send">
      <p v-if="data.scene.url" class="scene-link"><a :href="data.scene.url" target="_blank" rel="noopener noreferrer">{{ data.scene.title || data.scene.id }}<Icon name="external" :size="12" /></a></p>
      <p class="muted small">{{ $t("What this video has that the scene doesn't. Other {site} users vote on the edit; nothing is sent until you press Suggest.", { site: SITE }) }}</p>
      <p v-if="nothingToSuggest" class="ok-text">{{ $t("The scene already has everything this video has.") }}</p>

      <div v-if="f.performers.length || data.performers_not_on_site.length" class="field">{{ $t("Performers to add") }}
        <label v-for="p in f.performers" :key="p.id" class="check"><input v-model="p.on" type="checkbox">{{ p.name }}
          <span v-if="p.site_name && p.site_name !== p.name" class="muted small">· {{ p.site_name }}</span>
          <a v-if="p.url" :href="p.url" target="_blank" rel="noopener noreferrer" class="small">{{ SITE }} <Icon name="external" :size="11" /></a></label>
        <small v-if="data.performers_not_on_site.length" class="muted">{{ $t("Not on {site}, so not in the edit: {names}", { site: SITE, names: data.performers_not_on_site.map((p) => p.name).join(", ") }) }}</small>
      </div>

      <div v-if="f.tags.length || data.tags_not_on_site.length" class="field">{{ $tn("Tag to add", "Tags to add ({n})", f.tags.length, { n: f.tags.filter((g) => g.on).length }) }}
        <div class="chips"><button v-for="g in f.tags" :key="g.id" type="button" class="tchip" :class="{ on: g.on }" :aria-pressed="g.on"
          :title="g.site_name !== g.name ? g.site_name : undefined" @click="g.on = !g.on">{{ g.name }}</button></div>
        <small v-if="data.tags_not_on_site.length" class="muted">{{ $t("Not on {site}, so not in the edit: {names}", { site: SITE, names: data.tags_not_on_site.map((g) => g.name).join(", ") }) }}</small>
      </div>

      <div v-if="f.urls.length" class="field">{{ $t("Address to add") }}
        <label v-for="u in f.urls" :key="u.url" class="check"><input v-model="u.on" type="checkbox" :disabled="!u.site_id"><span class="mono small">{{ u.url }}</span>
          <span v-if="u.site" class="muted small">· {{ u.site }}</span></label>
        <small v-if="f.urls.some((u) => !u.site_id)" class="warn-text">{{ $t("{site} has no site for this address, so it can't be added.", { site: SITE }) }}</small>
      </div>

      <div v-if="f.studio" class="field">{{ $t("Studio") }}
        <label class="check"><input v-model="f.studio.on" type="checkbox">{{ f.studio.video }}
          <span class="muted small">· {{ $t("the scene has: {value}", { value: show("studio", f.studio.scene) }) }}</span></label>
      </div>

      <div v-for="(x, k) in f.values" :key="k" class="field">{{ LABELS[k] }}
        <label class="check top"><input v-model="x.on" type="checkbox">
          <span class="val"><span :class="{ long: k === 'details' }">{{ show(k, x.video) }}</span>
            <span class="muted small">{{ $t("the scene has: {value}", { value: show(k, x.scene) }) }}</span></span></label>
      </div>

      <label class="field">{{ $t("Note for the voters") }}<textarea v-model="f.comment" class="input" rows="2" maxlength="1000" /></label>
      <p v-if="data.sent" class="muted small">{{ $t("An edit was already suggested {time}:", { time: formatDateTime(data.sent.at) }) }}
        <a :href="data.sent.url" target="_blank" rel="noopener noreferrer">{{ $t("open it") }}</a></p>
    </form>

    <section v-else-if="step === 'sent'" class="sent">
      <p><strong>{{ $t("The edit is on {site}.", { site: SITE }) }}</strong></p>
      <p class="muted">{{ $t("Other users vote on it; once it's accepted, the next matching run brings the changes here.") }}</p>
      <a class="btn btn-primary" :href="sent.url" target="_blank" rel="noopener noreferrer"><Icon name="external" :size="16" />{{ $t("Open the edit on {site}", { site: SITE }) }}</a>
    </section>

    <template #footer>
      <template v-if="step === 'form' || step === 'sending'">
        <button class="btn" type="button" @click="emit('close')">{{ $t("Cancel") }}</button>
        <button class="btn btn-primary" type="submit" form="edit-form" :disabled="step === 'sending' || !f || !count">
          {{ step === "sending" ? $t("Sending…") : $tn("Suggest 1 change", "Suggest {n} changes", count) }}</button>
      </template>
      <button v-else class="btn" type="button" @click="emit('close')">{{ $t("Close") }}</button>
    </template>
  </ModalDialog>
</template>

<style scoped>
.vt { margin: 0 0 0.5rem; }
.scene-link { margin: 0; font-weight: 600; }
.scene-link a { display: inline-flex; align-items: center; gap: 0.3rem; }
.center { display: flex; align-items: center; gap: 0.6rem; padding: 1.5rem 0; justify-content: center; }
.form { display: flex; flex-direction: column; gap: 0.85rem; }
.field { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.84rem; font-weight: 600; }
.field .input, .field small, .field .small, .field .check { font-weight: 400; }
.check { display: flex; align-items: center; gap: 0.45rem; flex-wrap: wrap; }
.check.top { align-items: flex-start; }
.val { display: flex; flex-direction: column; gap: 0.15rem; min-width: 0; }
.long { white-space: pre-wrap; max-height: 8rem; overflow: auto; }
.chips { display: flex; flex-wrap: wrap; gap: 0.3rem; font-weight: 400; }
.tchip { border: 1px solid var(--border-strong); background: var(--panel-2); color: var(--text-dim); border-radius: 999px; padding: 0.15rem 0.6rem;
  font: 500 0.78rem var(--font); cursor: pointer; text-decoration: line-through; }
.tchip.on { color: var(--text); text-decoration: none; border-color: var(--accent); }
.sent { display: flex; flex-direction: column; gap: 0.6rem; align-items: flex-start; }
.small { font-size: 0.76rem; }
.warn-text { color: var(--warning); }
.ok-text { color: var(--success); }
</style>
