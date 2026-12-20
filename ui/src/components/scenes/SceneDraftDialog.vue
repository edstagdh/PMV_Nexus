<script setup>
// 4.2.0: "Submit to PMVStash…" -- by hand, admins only (backend/library_mixins/scene_contrib.py).
// 1. PMVStash is looked up again: a scene that may already be this video is shown first (link it
//    instead, or "None of these"). 2. The whole draft, every part with a tick to leave it out.
// 3. Sent: the draft opens on PMVStash (or its link shows), to be finished and submitted there.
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
const step = ref("loading");    // loading | maybe | form | sending | sent
const busy = ref("");
const sent = ref(null);
const f = ref(null);

onMounted(async () => {
  try {
    const d = await api(`/api/library/${encodeURIComponent(props.id)}/scene/draft`);
    data.value = d;
    const c = d.defaults, x = d.draft;
    f.value = {
      title: x.title, date: x.date || "", url: x.url || "", useUrl: !!x.url && c.link,
      useDesc: !!x.description && c.description, useMusic: !!x.music.length && c.music, details: "", detailsEdited: false,
      studio: x.studio ? { ...x.studio, on: true } : null,
      performers: x.performers.map((p) => ({ ...p, on: p.id ? true : c.unmatched_performers })),
      tags: x.tags.map((name) => ({ name, on: c.tags })),
      cover: d.video.has_cover && c.cover,
      // fingerprints carry the video's length: none without it
      phash: !!d.video.duration && !!x.phashes.length && c.phash, oshash: !!d.video.duration && d.video.has_file && c.oshash,
      md5: !!d.video.duration && d.video.has_file && c.md5,
    };
    f.value.details = autoDetails();
    step.value = d.maybe.length ? "maybe" : "form";
  } catch (err) { error.value = err.message || t("That didn't work"); step.value = "form"; }
});

function autoDetails() {
  const x = data.value.draft, v = f.value;
  const parts = [];
  if (v.useDesc && x.description) parts.push(x.description);
  if (v.useMusic && x.music.length) parts.push(`${t("Music")}:\n${x.music.join("\n")}`);
  return parts.join("\n\n");
}
function refreshDetails() { if (!f.value.detailsEdited) f.value.details = autoDetails(); }

const strong = computed(() => (data.value?.maybe || []).some((m) => m.why.includes("hash") || m.why.includes("link")));
const WHY = { hash: t("same perceptual hash"), link: t("links this PMVHaven video"), title: t("similar title") };
const lengthText = (d) => (d == null ? "" : d <= 1 ? t("same length") : t("length differs by {s} s", { s: d }));
const STATE = {
  linked: [t("linked on PMVStash"), "ok"], found: [t("found on PMVStash by name"), "ok"],
  several: [t("several on PMVStash with this name — pick on the site"), "warn"],
  tpdb: [t("not on PMVStash — on ThePornDB"), "warn"], unknown: [t("not on PMVStash"), "warn"],
};

async function linkInstead(m) {
  busy.value = m.id;
  try {
    await api(`/api/library/${encodeURIComponent(props.id)}/scene/link`, { method: "POST", body: { scene: m.id } });
    toast(t("Matched with “{title}”", { title: m.title || m.id }), { type: "success" });
    emit("done"); emit("close");
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}

const picked = computed(() => {
  const v = f.value;
  if (!v) return null;
  return {
    title: v.title.trim(), date: v.date, details: v.details.trim(), url: v.useUrl ? v.url.trim() : "",
    studio: v.studio?.on && v.studio.name ? { name: v.studio.name, id: v.studio.id || null } : null,
    performers: v.performers.filter((p) => p.on).map((p) => ({ name: p.name, id: p.id || null })),
    tags: v.tags.filter((g) => g.on).map((g) => g.name),
    cover: v.cover, phash: v.phash, oshash: v.oshash, md5: v.md5,
  };
});
const canSend = computed(() => !!picked.value?.title);

async function send() {
  const openTab = data.value.defaults.open_draft === "tab";
  // opened now, while it's still the click (a tab opened after the answer would be blocked)
  const win = openTab ? window.open("about:blank", "_blank") : null;
  step.value = "sending";
  try {
    const r = await api(`/api/library/${encodeURIComponent(props.id)}/scene/draft`, { method: "POST", body: picked.value });
    sent.value = r;
    if (win) { try { win.opener = null; win.location.href = r.url; } catch { /* the link below still works */ } }
    step.value = "sent";
    emit("done");
  } catch (err) {
    win?.close();
    toast(err.message || t("PMVStash didn't take the draft"), { type: "error" });
    step.value = "form";
  }
}
</script>

<template>
  <ModalDialog :title="$t('Submit to {site}', { site: SITE })" width="44rem" @close="emit('close')">
    <p class="muted small vt">{{ title }}</p>
    <p v-if="error" class="error-text">{{ error }}</p>

    <div v-if="step === 'loading'" class="center muted"><span class="spinner" />{{ $t("Looking {site} up again first…", { site: SITE }) }}</div>

    <!-- 1. maybe PMVStash has it already -->
    <section v-else-if="step === 'maybe'" class="maybe">
      <p :class="strong ? 'warn' : 'muted'">{{ strong
        ? $t("{site} may already have this video — please check before making a new scene:", { site: SITE })
        : $t("These {site} scenes have a similar title — is one of them this video?", { site: SITE }) }}</p>
      <ul class="cands">
        <li v-for="m in data.maybe" :key="m.id">
          <img v-if="m.image" :src="m.image" alt="" loading="lazy" referrerpolicy="no-referrer">
          <span class="info"><strong>{{ m.title || m.id }}</strong>
            <span class="muted small">{{ [m.studio, m.date, m.duration ? formatDuration(m.duration) : "", lengthText(m.duration_diff), ...m.why.map((w) => WHY[w])].filter(Boolean).join(" · ") }}</span></span>
          <a v-if="m.url" :href="m.url" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-icon btn-sm" :title="$t('Open on {site}', { site: SITE })"><Icon name="external" :size="14" /></a>
          <button class="btn btn-sm btn-primary" :disabled="!!busy" @click="linkInstead(m)">{{ busy === m.id ? $t("Linking…") : $t("This is the one") }}</button>
        </li>
      </ul>
    </section>

    <!-- 2. the draft -->
    <form v-else-if="(step === 'form' || step === 'sending') && f" id="draft-form" class="form" @submit.prevent="send">
      <p class="muted small">{{ $t("Nothing is sent until you press Submit draft. Untick anything you don't want in the draft.") }}</p>
      <label class="field">{{ $t("Title") }}<input v-model="f.title" class="input" maxlength="500" required></label>
      <div class="two">
        <label class="field">{{ $t("Date") }}<input v-model="f.date" class="input" type="date"></label>
        <div class="field">{{ $t("Studio (the creator)") }}
          <span v-if="f.studio" class="inline"><input v-model="f.studio.on" type="checkbox" :aria-label="$t('Include the studio')">
            <input v-model="f.studio.name" class="input" maxlength="200" :disabled="!f.studio.on" @input="f.studio.id = null">
            <span v-if="f.studio.id" class="tag ok" :title="$t('Known on {site}', { site: SITE })">✓</span></span>
          <span v-else class="muted small">{{ $t("None") }}</span>
        </div>
      </div>
      <div class="field">{{ $t("Details") }}
        <span class="inline small">
          <label class="check"><input v-model="f.useDesc" type="checkbox" :disabled="!data.draft.description" @change="refreshDetails">{{ $t("Description") }}</label>
          <label class="check"><input v-model="f.useMusic" type="checkbox" :disabled="!data.draft.music.length" @change="refreshDetails">{{ $tn("Music (1 song)", "Music ({n} songs)", data.draft.music.length) }}</label>
          <button v-if="f.detailsEdited" type="button" class="btn btn-ghost btn-sm" @click="f.detailsEdited = false; refreshDetails()">{{ $t("Reset") }}</button>
        </span>
        <textarea v-model="f.details" class="input" rows="5" maxlength="20000" @input="f.detailsEdited = true" />
      </div>
      <div class="field">{{ $t("Address") }}
        <span class="inline"><input v-model="f.useUrl" type="checkbox" :disabled="!f.url" :aria-label="$t('Include the address')">
          <input v-model="f.url" class="input mono" maxlength="1000" :disabled="!f.useUrl" placeholder="https://"></span>
      </div>
      <div class="field">{{ $t("Performers") }}
        <p v-if="!f.performers.length" class="muted small">{{ $t("None listed") }}</p>
        <ul class="perfs">
          <li v-for="p in f.performers" :key="p.name">
            <label class="check"><input v-model="p.on" type="checkbox">{{ p.name }}</label>
            <span class="tag" :class="STATE[p.state]?.[1]">{{ STATE[p.state]?.[0] }}<template v-if="p.site_name && p.site_name !== p.name"> · {{ p.site_name }}</template></span>
            <a v-if="p.url" :href="p.url" target="_blank" rel="noopener noreferrer" class="small">{{ SITE }} <Icon name="external" :size="11" /></a>
            <a v-if="p.tpdb_url" :href="p.tpdb_url" target="_blank" rel="noopener noreferrer" class="small">ThePornDB <Icon name="external" :size="11" /></a>
          </li>
        </ul>
        <small v-if="f.performers.some((p) => !p.id && p.on)" class="muted">{{ $t("Performers without a {site} id go by name: you pick or add them on {site} when you finish the draft.", { site: SITE }) }}</small>
      </div>
      <div class="field">{{ $tn("Tag", "Tags ({n})", f.tags.length, { n: f.tags.filter((g) => g.on).length }) }}
        <span v-if="f.tags.length" class="inline small">
          <button type="button" class="btn btn-ghost btn-sm" @click="f.tags.forEach((g) => (g.on = true))">{{ $t("All") }}</button>
          <button type="button" class="btn btn-ghost btn-sm" @click="f.tags.forEach((g) => (g.on = false))">{{ $t("None") }}</button></span>
        <div class="chips"><button v-for="g in f.tags" :key="g.name" type="button" class="tchip" :class="{ on: g.on }" :aria-pressed="g.on" @click="g.on = !g.on">{{ g.name }}</button></div>
        <small class="muted">{{ $t("{site} matches tags by name; ones it doesn't know show on the draft.", { site: SITE }) }}</small>
      </div>
      <div class="field">{{ $t("Cover") }}
        <label class="check"><input v-model="f.cover" type="checkbox" :disabled="!data.video.has_cover">
          <img v-if="data.video.has_cover" class="cover" :src="`/api/library/${encodeURIComponent(id)}/thumbnail`" alt="">
          <span v-else class="muted small">{{ $t("This video has no thumbnail") }}</span></label>
      </div>
      <div class="field">{{ $t("Fingerprints") }} <span class="muted small">{{ data.video.duration ? formatDuration(data.video.duration) : $t("length unknown") }}</span>
        <label class="check"><input v-model="f.phash" type="checkbox" :disabled="!data.draft.phashes.length || !data.video.duration">
          {{ $tn("Perceptual hash", "Perceptual hashes ({n})", data.draft.phashes.length) }} <span class="mono muted small">{{ data.draft.phashes.join(", ") }}</span></label>
        <label class="check"><input v-model="f.oshash" type="checkbox" :disabled="!data.video.has_file || !data.video.duration">{{ $t("OSHash (worked out when sent)") }}</label>
        <label class="check"><input v-model="f.md5" type="checkbox" :disabled="!data.video.has_file || !data.video.duration">{{ $t("MD5 (worked out when sent — reads the whole file)") }}</label>
        <small v-if="!data.video.duration" class="warn-text">{{ $t("This video's length isn't known, so no fingerprint can go with the draft (Repair the video to read its length).") }}</small>
        <small v-else-if="!f.phash && !f.oshash && !f.md5" class="warn-text">{{ $t("Without a fingerprint, nobody can match their copy to this scene.") }}</small>
      </div>
      <p v-if="data.sent" class="muted small">{{ $t("A draft was already sent {time}:", { time: formatDateTime(data.sent.at) }) }}
        <a :href="data.sent.url" target="_blank" rel="noopener noreferrer">{{ $t("open it") }}</a></p>
    </form>

    <!-- 3. sent -->
    <section v-else-if="step === 'sent'" class="sent">
      <p><strong>{{ $t("The draft is on {site}.", { site: SITE }) }}</strong></p>
      <p class="muted">{{ $t("Finish it there: check the performers and tags it couldn't match, then submit it. Unfinished drafts expire (on StashDB after 24 hours). Once the scene is approved, the daily match links this video.") }}</p>
      <a class="btn btn-primary" :href="sent.url" target="_blank" rel="noopener noreferrer"><Icon name="external" :size="16" />{{ $t("Open the draft on {site}", { site: SITE }) }}</a>
    </section>

    <template #footer>
      <template v-if="step === 'maybe'">
        <button class="btn" type="button" @click="emit('close')">{{ $t("Cancel") }}</button>
        <button class="btn btn-primary" type="button" :disabled="!!busy" @click="step = 'form'">{{ $t("None of these — make a draft") }}</button>
      </template>
      <template v-else-if="step === 'form' || step === 'sending'">
        <button class="btn" type="button" @click="emit('close')">{{ $t("Cancel") }}</button>
        <button class="btn btn-primary" type="submit" form="draft-form" :disabled="step === 'sending' || !f || !canSend">
          {{ step === "sending" ? $t("Sending…") : $t("Submit draft") }}</button>
      </template>
      <button v-else class="btn" type="button" @click="emit('close')">{{ $t("Close") }}</button>
    </template>
  </ModalDialog>
</template>

<style scoped>
.vt { margin: 0 0 0.5rem; }
.center { display: flex; align-items: center; gap: 0.6rem; padding: 1.5rem 0; justify-content: center; }
.form { display: flex; flex-direction: column; gap: 0.85rem; }
.field { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.84rem; font-weight: 600; }
.field .input, .field small, .field .small { font-weight: 400; }
.two { display: grid; grid-template-columns: 11rem 1fr; gap: 0.75rem; }
.inline { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.inline .input { flex: 1; min-width: 0; }
.check { display: flex; align-items: center; gap: 0.45rem; font-weight: 400; }
.perfs { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.3rem; font-weight: 400; }
.perfs li { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.tag { font-size: 0.72rem; padding: 0.05rem 0.45rem; border-radius: 999px; background: var(--panel-2); color: var(--text-2); border: 1px solid var(--border); }
.tag.ok { color: var(--success); border-color: color-mix(in srgb, var(--success) 45%, transparent); }
.tag.warn { color: var(--warning); border-color: color-mix(in srgb, var(--warning) 45%, transparent); }
.chips { display: flex; flex-wrap: wrap; gap: 0.3rem; font-weight: 400; }
.tchip { border: 1px solid var(--border-strong); background: var(--panel-2); color: var(--text-dim); border-radius: 999px; padding: 0.15rem 0.6rem;
  font: 500 0.78rem var(--font); cursor: pointer; text-decoration: line-through; }
.tchip.on { color: var(--text); text-decoration: none; border-color: var(--accent); }
.cover { width: 10rem; aspect-ratio: 16 / 9; object-fit: cover; border-radius: var(--radius); background: var(--panel-2); }
.maybe .warn { color: var(--warning); }
.cands { list-style: none; margin: 0.5rem 0 0; padding: 0; display: flex; flex-direction: column; gap: 0.375rem; }
.cands li { display: flex; align-items: center; gap: 0.625rem; padding: 0.375rem; border: 1px solid var(--border); border-radius: var(--radius); }
.cands img { width: 6rem; aspect-ratio: 16 / 9; object-fit: cover; border-radius: var(--radius); flex-shrink: 0; }
.info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.15rem; font-size: 0.875rem; }
.sent { display: flex; flex-direction: column; gap: 0.6rem; align-items: flex-start; }
.small { font-size: 0.76rem; }
.warn-text { color: var(--warning); }
@media (max-width: 40rem) { .two { grid-template-columns: 1fr; } }
</style>
