<script setup>
// Upload a video from this computer, as a few steps:
//  1. pick the file and fill in its details; the details go first
//     (POST /api/library/local), then the file itself streamed as the body
//     of PUT /api/library/local/{id}, with progress;
//  2. the server checks it (GET /api/library/local/{id}, polled): kept as it
//     is, re-packed into MP4, or -- when browsers can't play it -- converted
//     with the codec picked here (ConvertStep), unless Server Settings say to
//     do that automatically. Only then is it added to the library;
//  3. choose the thumbnail (ThumbnailStep) and 4. the preview clips (PreviewStep).
// 3.17.0: three ways to give the details (mode): typed here; a PMVHaven link (the site's
// details: a video you downloaded before, brought in as the site's video); or a link plus your
// own details, where the single values that differ are reviewed first (ConflictReview).
import { t } from "../lib/i18n.js";
import { askConfirm } from "../stores/confirm.js";
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import Icon from "../components/Icon.vue";
import TagInput from "../components/TagInput.vue";
import ConvertStep from "../components/upload/ConvertStep.vue";
import ThumbnailStep from "../components/upload/ThumbnailStep.vue";
import PreviewStep from "../components/upload/PreviewStep.vue";
import ConflictReview from "../components/upload/ConflictReview.vue";
import { api, qs } from "../lib/api.js";
import { formatBytes } from "../lib/format.js";
import { toast } from "../stores/toast.js";

// Only these: anything else is refused here before a byte is sent (and again by
// the server, which also checks the file's contents -- backend/upload_safety.py).
const EXTENSIONS = [".mp4", ".m4v", ".mkv", ".webm", ".mov", ".avi", ".wmv", ".ts"];
const ACCEPT = EXTENSIONS.join(",");
const emptyForm = () => ({ title: "", creator: "", upload_date: "", description: "", performers: [], tags: [], music: [], flags: [] });

const file = ref(null);
const form = ref(emptyForm());
const creators = ref([]);
const dragOver = ref(false);
// idle | uploading | processing (server checks/converts) | convert (needs the codec choice)
// | thumbnail | preview | done | failed
const state = ref("idle");
const status = ref(null); // GET /api/library/local/{id}
const plan = ref(null);   // preview-plan: duration + suggested clip times
const progress = ref({ loaded: 0, total: 0, speed: 0 });
const error = ref("");
const result = ref(null);
let xhr = null;
let uploadId = null;

// ---- 3.17.0: details from a PMVHaven link ----
const mode = ref("manual");          // manual | link | link_details
const link = ref("");
const stashLink = ref("");           // 3.17.9: a PMVStash scene, instead of the PMVHaven link or with it
const found = ref(null);             // POST /api/library/local/link: the site's details (+ "stash", "base")
const looking = ref(false);
const linkError = ref("");
const conflicts = ref(null);         // shown in ConflictReview
const resolutions = ref({});
const linked = computed(() => mode.value !== "manual");
const hasLink = computed(() => !!(link.value.trim() || stashLink.value.trim()));
// 3.17.10: which details PMVStash's are used for, for this upload (starts as Server Settings → PMVStash)
const stashPrefer = ref(null);
const PREFER = [["title", t("Title")], ["description", t("Description")], ["upload_date", t("Upload date")], ["creator", t("Creator")]];
const links = () => ({ link: link.value.trim(), stash_link: stashLink.value.trim(), stash_prefer: stashPrefer.value });
async function togglePrefer(field, on) {
  const now = new Set(stashPrefer.value || found.value?.prefer || []);
  if (on) now.add(field); else now.delete(field);
  stashPrefer.value = PREFER.map(([f]) => f).filter((f) => now.has(f));
  resolutions.value = {};
  await lookUp(true);
}
const SITE_LABEL = { pmvstash: "PMVStash", pmvhaven: "PMVHaven" };   // i18n-ignore: site names
const baseLabel = computed(() => SITE_LABEL[found.value?.base] || "PMVHaven");
async function lookUp(keep = false) {
  if (!hasLink.value) return;
  looking.value = true; linkError.value = ""; resolutions.value = {};
  if (keep !== true) { found.value = null; stashPrefer.value = null; }
  try {
    found.value = await api("/api/library/local/link", { method: "POST", body: links() });
    stashPrefer.value = found.value.prefer || null;
  }
  catch (err) { linkError.value = err.message || t("Couldn't look up that link"); }
  finally { looking.value = false; }
}
function linkChanged() { found.value = null; linkError.value = ""; resolutions.value = {}; }
function setMode(m) {
  if (m === mode.value) return;
  // a title made from the file name would always differ from the site's
  if (m !== "manual" && file.value && form.value.title === titleFromName(file.value)) form.value.title = "";
  if (m === "manual" && file.value && !form.value.title) form.value.title = titleFromName(file.value);
  mode.value = m;
  resolutions.value = {};
}
const titleFromName = (f) => f.name.replace(/\.[^.]+$/, "").replace(/[_.]+/g, " ").trim();
const siteText = (d) => [d.creator, d.upload_date].filter(Boolean).join(" · ");

onMounted(async () => {
  try { creators.value = (await api(`/api/library/suggest?${qs({ field: "creators", q: "", limit: 500 })}`)).items.map((i) => i.value); } catch { /* no suggestions */ }
});

function choose(f) {
  if (!f) return;
  const ext = (f.name.match(/\.[^.]+$/)?.[0] || "").toLowerCase();
  if (!EXTENSIONS.includes(ext)) {
    file.value = null;
    error.value = t("“{name}” can't be uploaded: only {formats} video files are allowed.", { name: f.name, formats: EXTENSIONS.join(", ") });
    toast(error.value, { type: "error", timeout: 6000 });
    return;
  }
  if (!f.size) {
    file.value = null;
    error.value = t("“{name}” is empty.", { name: f.name });
    return;
  }
  file.value = f;
  if (!form.value.title && !linked.value) form.value.title = titleFromName(f);
  error.value = "";
}
function onDrop(e) { dragOver.value = false; choose(e.dataTransfer?.files?.[0]); }

const percent = computed(() => (progress.value.total ? Math.floor((progress.value.loaded / progress.value.total) * 100) : 0));
const eta = computed(() => {
  const { loaded, total, speed } = progress.value;
  if (!speed) return "";
  const s = Math.round((total - loaded) / speed);
  return s > 90 ? t("{n} min left", { n: Math.round(s / 60) }) : t("{n} s left", { n: s });
});
const canSend = computed(() => file.value && state.value !== "uploading"
  && (linked.value ? !!found.value : form.value.title.trim()));

async function upload() {
  if (!canSend.value) return;
  error.value = "";
  const f = file.value;
  if (mode.value === "link_details") {
    // the server compares your details with the site's; differences are decided first
    try {
      const r = await api("/api/library/local/link", { method: "POST", body: { ...links(), title: form.value.title,
        creator: form.value.creator, upload_date: form.value.upload_date || null, description: form.value.description } });
      found.value = r;
      const open = r.conflicts.filter((c) => !["mine", "site"].includes(resolutions.value[c.field]));
      if (open.length) { conflicts.value = r.conflicts; return; }
    } catch (err) { error.value = err.message || t("Couldn't look up that link"); return; }
  }
  try {
    ({ upload_id: uploadId } = await api("/api/library/local", {
      method: "POST",
      body: { ...form.value, upload_date: form.value.upload_date || null, filename: f.name, size: f.size,
              mode: mode.value, link: linked.value ? link.value.trim() : "", stash_link: linked.value ? stashLink.value.trim() : "", stash_prefer: stashPrefer.value,
              resolutions: mode.value === "link_details" ? resolutions.value : {},
              modified: f.lastModified || null },
    }));
  } catch (err) { error.value = err.message || t("The upload couldn't start"); return; }

  state.value = "uploading";
  progress.value = { loaded: 0, total: f.size, speed: 0 };
  const started = Date.now();
  xhr = new XMLHttpRequest();
  xhr.open("PUT", `/api/library/local/${uploadId}`);
  xhr.setRequestHeader("Content-Type", "application/octet-stream");
  xhr.upload.onprogress = (e) => {
    const secs = (Date.now() - started) / 1000;
    progress.value = { loaded: e.loaded, total: e.total || f.size, speed: secs > 0.5 ? e.loaded / secs : 0 };
  };
  xhr.onload = () => {
    let data = null;
    try { data = JSON.parse(xhr.responseText); } catch { /* not JSON */ }
    if (xhr.status >= 200 && xhr.status < 300) {
      onStatus(data);
    } else {
      state.value = "failed";
      error.value = data?.detail || t("The upload failed ({status})", { status: xhr.status });
    }
    xhr = null;
  };
  xhr.onerror = () => { state.value = "failed"; error.value = t("The connection was lost during the upload"); xhr = null; };
  xhr.onabort = () => { state.value = "idle"; error.value = t("Upload cancelled"); xhr = null; api(`/api/library/local/${uploadId}`, { method: "DELETE" }).catch(() => {}); };
  xhr.send(f);
}
// ---- after the file arrived: follow the server's check / conversion ----
let poll = null;
const checks = ref([]); // safety checks the server ran (virus scan, VirusTotal) -- shown when it's done
const PROCESSING = ["queued", "checking", "scanning", "remuxing", "converting", "finishing"];
async function onStatus(s) {
  status.value = s;
  clearTimeout(poll);
  if (PROCESSING.includes(s.state)) {
    state.value = "processing";
    poll = setTimeout(refresh, 1000);
  } else if (s.state === "needs_conversion") {
    state.value = "convert";
  } else if (s.state === "done") {
    result.value = s.item;
    checks.value = s.checks || [];
    toast(t("“{title}” is in the library", { title: s.item.title }), { type: "success" });
    try { plan.value = await api(`/api/library/${encodeURIComponent(s.item.id)}/preview-plan`); } catch { plan.value = { duration: 0, timestamps: [] }; }
    try { result.value = await api(`/api/library/${encodeURIComponent(s.item.id)}/item`); } catch { /* keep what we have */ }
    state.value = "thumbnail";
  } else {
    state.value = "failed";
    error.value = s.message || t("The upload failed");
  }
}
async function refresh() {
  try { onStatus(await api(`/api/library/local/${uploadId}`)); }
  catch (err) { state.value = "failed"; error.value = err.message || t("Lost track of the upload"); }
}
const busy = ref(false);
async function convert(choice) {
  busy.value = true;
  try { onStatus(await api(`/api/library/local/${uploadId}/convert`, { method: "POST", body: choice })); }
  catch (err) { toast(err.message || t("Could not start the conversion"), { type: "error" }); }
  finally { busy.value = false; }
}
async function cancelProcessing() {
  if (!(await askConfirm(t("Cancel this upload? The uploaded file is deleted."), { ok: t("Yes, cancel"), danger: true }))) return;
  clearTimeout(poll);
  try { await api(`/api/library/local/${uploadId}`, { method: "DELETE" }); } catch { /* gone already */ }
  state.value = "idle";
  status.value = null;
  error.value = t("Upload cancelled");
}
const stepLabel = computed(() => ({
  queued: t("Waiting in line…"), checking: t("Checking the file…"), scanning: t("Scanning for viruses…"), remuxing: t("Re-packing into MP4…"),
  converting: t("Converting…"), finishing: t("Making the thumbnail and preview…"),
}[status.value?.state] || t("Working…")));

function cancel() { xhr?.abort(); }
function resolved(picks) { resolutions.value = picks; conflicts.value = null; upload(); }
function another() {
  file.value = null; form.value = emptyForm(); state.value = "idle"; result.value = null; error.value = "";
  status.value = null; plan.value = null; uploadId = null;
  link.value = ""; stashLink.value = ""; stashPrefer.value = null; found.value = null; linkError.value = ""; resolutions.value = {};
}

// Leaving the page mid-upload would cancel it: ask first.
function beforeUnload(e) { if (state.value === "uploading") { e.preventDefault(); e.returnValue = ""; } }
onMounted(() => window.addEventListener("beforeunload", beforeUnload));
onBeforeUnmount(() => { window.removeEventListener("beforeunload", beforeUnload); xhr?.abort(); clearTimeout(poll); });
</script>

<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1>{{ $t("Upload") }}</h1>
        <p>{{ $t("Add a video from this computer to the library. A file browsers can't play is re-packed into MP4, or converted if it has to be; then you choose its thumbnail and preview clip. With details typed here it isn't linked to PMVHaven, so it's never synced with it; with a PMVHaven link it becomes that PMVHaven video — for a video you downloaded before you had this app. A PMVStash scene (instead or as well) gives a PMV that isn't on PMVHaven its details, and matches the video with the scene.") }}</p>
      </div>
    </header>

    <section v-if="state === 'processing'" class="card panel">
      <h2>{{ stepLabel }}</h2>
      <p class="help-text">{{ status?.message }}</p>
      <div class="progress-box">
        <div class="bar" :class="{ indeterminate: status?.progress == null }"><div :style="{ width: `${status?.progress ?? 30}%` }" /></div>
      </div>
      <p class="muted small">{{ $t("You can leave this page: the work carries on and the video appears in the library when it's ready (the thumbnail and preview steps are then skipped — use the video's ⋮ menu for the thumbnail).") }}</p>
      <ul v-if="status?.checks?.length" class="checks"><li v-for="c in status.checks" :key="c.name" :class="c.ok ? 'ok-text' : 'muted'">{{ c.ok ? "✓" : "–" }} {{ c.name }}: {{ c.result }}</li></ul>
      <p v-if="status?.state === 'queued'" class="muted small">{{ $t("Uploads are checked one at a time, in the order they arrived.") }}</p>
      <div v-if="['queued', 'converting', 'checking', 'scanning', 'remuxing'].includes(status?.state)" class="form-actions">
        <button class="btn btn-sm" @click="cancelProcessing">{{ $t("Cancel") }}</button></div>
    </section>

    <ConvertStep v-else-if="state === 'convert'" :status="status" :busy="busy" @convert="convert" @cancel="cancelProcessing" />

    <ThumbnailStep v-else-if="state === 'thumbnail' && result" :item="result" :duration="plan?.duration || 0" :stash-cover="found?.stash?.image || null"
                   @update="result = $event" @next="state = 'preview'" />

    <PreviewStep v-else-if="state === 'preview' && result" :item="result" :plan="plan"
                 @update="result = $event" @back="state = 'thumbnail'" @finish="state = 'done'" />

    <section v-else-if="state === 'done' && result" class="card panel done">
      <h2>✅ {{ $t("“{title}” is in the library", { title: result.title }) }}</h2>
      <ul v-if="checks.length" class="checks"><li v-for="c in checks" :key="c.name" :class="c.ok ? 'ok-text' : 'muted'">{{ c.ok ? "✓" : "–" }} {{ c.name }}: {{ c.result }}</li></ul>
      <div class="form-actions">
        <RouterLink :to="{ name: 'video', params: { id: result.id } }" class="btn btn-primary btn-sm"><Icon name="play" />{{ $t("Open it") }}</RouterLink>
        <button class="btn btn-sm" @click="another">{{ $t("Upload another") }}</button>
      </div>
    </section>

    <form v-else class="card panel" @submit.prevent="upload">
      <label class="drop" :class="{ over: dragOver, has: file }" @dragover.prevent="dragOver = true" @dragleave="dragOver = false" @drop.prevent="onDrop">
        <input type="file" :accept="ACCEPT" class="sr-only" :disabled="state === 'uploading'" @change="choose($event.target.files[0])">
        <Icon name="upload" :size="28" class="drop-icon" />
        <span v-if="file"><strong>{{ file.name }}</strong> · {{ formatBytes(file.size) }}<br><span class="muted">{{ $t("Click or drop to pick another file") }}</span></span>
        <span v-else><strong>{{ $t("Choose a video file") }}</strong> {{ $t("or drop it here") }}<br><span class="muted">{{ $t("Only {formats}", { formats: EXTENSIONS.map((e) => e.slice(1)).join(", ") }) }}</span></span>
      </label>

      <div class="form-row">
        <span class="label">{{ $t("Details") }}</span>
        <div class="seg" role="radiogroup" :aria-label="$t('Details')">
          <button type="button" class="btn btn-sm" role="radio" :aria-checked="mode === 'manual'" :class="{ active: mode === 'manual' }" @click="setMode('manual')">{{ $t("Type them") }}</button>
          <button type="button" class="btn btn-sm" role="radio" :aria-checked="mode === 'link'" :class="{ active: mode === 'link' }" @click="setMode('link')">{{ $t("From a link") }}</button>
          <button type="button" class="btn btn-sm" role="radio" :aria-checked="mode === 'link_details'" :class="{ active: mode === 'link_details' }" @click="setMode('link_details')">{{ $t("Link + my details") }}</button>
        </div>
      </div>
      <template v-if="linked">
        <div class="form-row">
          <label class="label" for="up-link">{{ $t("PMVHaven link") }}<small>{{ $t("The page of the video this file is.") }}</small></label>
          <div class="link-row">
            <input id="up-link" v-model="link" class="input" maxlength="500" placeholder="https://pmvhaven.com/video/…" @input="linkChanged" @keydown.enter.prevent="lookUp">  <!-- i18n-ignore: an address -->
          </div>
        </div>
        <div class="form-row">
          <label class="label" for="up-stash">{{ $t("PMVStash scene") }}<small>{{ $t("Instead, or as well — for a PMV that isn't on PMVHaven.") }}</small></label>
          <div class="link-row">
            <input id="up-stash" v-model="stashLink" class="input" maxlength="500" placeholder="https://pmvstash.org/scenes/…" @input="linkChanged" @keydown.enter.prevent="lookUp">  <!-- i18n-ignore: an address -->
            <button class="btn btn-sm" type="button" :disabled="looking || !hasLink" @click="lookUp"><Icon name="search" :size="15" />{{ looking ? $t("Looking up…") : $t("Look up") }}</button>
          </div>
        </div>
        <p v-if="linkError" class="error-text">{{ linkError }}</p>
        <div v-if="found" class="site-box">
          <div class="site-head"><strong>{{ found.details.title }}</strong><span class="muted small">{{ siteText(found.details) }}</span></div>
          <p v-if="found.details.description" class="site-desc muted small">{{ found.details.description }}</p>
          <p class="muted small">{{ [$tn("{n} performer", "{n} performers", found.details.performers.length), $tn("{n} tag", "{n} tags", found.details.tags.length), $tn("{n} song", "{n} songs", found.details.music.length)].join(" · ") }}
            · <a :href="found.url" target="_blank" rel="noopener noreferrer">{{ found.site_label }}</a></p>
          <p v-if="found.base === 'pmvstash'" class="muted small">{{ $t("Not on PMVHaven: added as your own video with these details, matched with the PMVStash scene.") }}</p>
          <p v-else-if="found.stash" class="muted small">{{ $t("Matched with the PMVStash scene “{title}” too: its tags and performers are added.", { title: found.stash.title || found.stash.scene_id }) }}
            · <a :href="found.stash.url" target="_blank" rel="noopener noreferrer">PMVStash</a></p>  <!-- i18n-ignore: site name -->
          <p v-if="found.stash?.note" class="muted small">{{ found.stash.note }}</p>
          <div v-if="found.stash && found.base === 'pmvhaven'" class="prefer">
            <span class="muted small">{{ $t("Use PMVStash’s:") }}</span>
            <label v-for="[f, name] in PREFER" :key="f" class="check small">
              <input type="checkbox" :checked="(stashPrefer || []).includes(f)" :disabled="looking" @change="togglePrefer(f, $event.target.checked)">{{ name }}
            </label>
            <span class="muted small">{{ $t("(the default: Server Settings → Performers → PMVStash’s details)") }}</span>
          </div>
          <p v-if="mode === 'link_details'" class="muted small">{{ $t("Your details below are added to these: performers, tags, music and flags together; a title, creator, date or description that differs is shown to you before the upload starts. Leave a field empty to use {site}’s.", { site: baseLabel }) }}</p>
        </div>
      </template>

      <template v-if="mode !== 'link'">
      <div class="form-row">
        <label class="label" for="up-title">{{ $t("Title") }}</label>
        <input id="up-title" v-model="form.title" class="input" maxlength="300" :required="mode === 'manual'">
      </div>
      <div class="form-row">
        <label class="label" for="up-creator">{{ $t("Creator") }}<small>{{ $t("Also the folder it's saved in.") }}</small></label>
        <input id="up-creator" v-model="form.creator" class="input" list="up-creators" :placeholder="$t('Unknown')" maxlength="120">
        <datalist id="up-creators"><option v-for="c in creators" :key="c" :value="c" /></datalist>
      </div>
      <div class="form-row">
        <label class="label" for="up-date">{{ $t("Upload date") }}<small>{{ $t("Optional — when it was published.") }}</small></label>
        <input id="up-date" v-model="form.upload_date" class="input date" type="date">
      </div>
      <div class="form-row top">
        <label class="label" for="up-desc">{{ $t("Description") }}</label>
        <textarea id="up-desc" v-model="form.description" class="input area" rows="3" maxlength="10000" />
      </div>
      <div class="form-row"><span class="label">{{ $t("Performers") }}</span><TagInput keep-open show-all v-model="form.performers" field="performers" chip-class="chip-performer" :placeholder="$t('Type a name…')" /></div>
      <div class="form-row"><span class="label">{{ $t("Tags") }}</span><TagInput keep-open show-all v-model="form.tags" field="tags" chip-class="chip-tag" :placeholder="$t('Type a tag…')" /></div>
      <div class="form-row"><span class="label">{{ $t("Music") }}</span><TagInput keep-open show-all v-model="form.music" field="music" chip-class="chip-music" :placeholder="$t('Song — Artist')" /></div>
      <div class="form-row"><span class="label">{{ $t("Content flags") }}</span><TagInput keep-open show-all v-model="form.flags" field="flags" :placeholder="$t('e.g. Explicit content')" /></div>
      </template>

      <div v-if="state === 'uploading'" class="progress-box">
        <div class="bar"><div :style="{ width: `${percent}%` }" /></div>
        <span class="muted small">{{ percent }}% · {{ $t("{done} of {total}", { done: formatBytes(progress.loaded), total: formatBytes(progress.total) }) }}
          <template v-if="progress.speed"> · {{ formatBytes(progress.speed) }}/s · {{ eta }}</template></span>
      </div>
      <p v-if="error" class="error-text">{{ error }}</p>
      <div class="form-actions">
        <button class="btn btn-primary" type="submit" :disabled="!canSend">{{ state === "uploading" ? $t("Uploading…") : $t("Upload") }}</button>
        <button v-if="state === 'uploading'" class="btn" type="button" @click="cancel">{{ $t("Cancel") }}</button>
      </div>
    </form>
    <ConflictReview v-if="conflicts" :conflicts="conflicts" :resolutions="resolutions" :site="baseLabel" @close="conflicts = null" @resolved="resolved" />
  </div>
</template>

<style scoped>
.seg { display: flex; gap: 0.25rem; flex-wrap: wrap; }
.link-row { display: flex; gap: 0.375rem; flex: 1; min-width: 0; }
.prefer { display: flex; flex-wrap: wrap; gap: 0.25rem 0.75rem; align-items: center; margin-top: 0.25rem; }
.prefer .check { display: inline-flex; gap: 0.3rem; align-items: center; }
.link-row .input { flex: 1; min-width: 0; }
.site-box { border: 1px solid var(--border); border-radius: var(--radius); padding: 0.625rem 0.75rem; display: flex; flex-direction: column; gap: 0.25rem; }
.site-box p { margin: 0; }
.site-head { display: flex; flex-wrap: wrap; gap: 0.25rem 0.75rem; align-items: baseline; }
.site-desc { white-space: pre-line; max-height: 4.5rem; overflow: hidden; }
.checks { list-style: none; margin: 0.25rem 0 0.5rem; padding: 0; display: flex; flex-direction: column; gap: 0.2rem; font-size: 0.84rem; }
.drop { display: flex; align-items: center; gap: 1rem; padding: 1.25rem; border: 2px dashed var(--border-strong); border-radius: var(--radius-lg);
  cursor: pointer; font-size: 0.9rem; transition: border-color 0.15s, background 0.15s; }
.drop:hover, .drop.over { border-color: var(--accent); background: var(--accent-soft); }
.drop.has { border-style: solid; }
.drop-icon { color: var(--accent); }
.form-row.top { align-items: start; }
.area { height: auto; padding: 0.5rem 0.75rem; resize: vertical; font: inherit; }
.date { max-width: 12rem; }
.progress-box { display: flex; flex-direction: column; gap: 0.375rem; }
.bar { height: 0.5rem; border-radius: 1rem; background: var(--panel-2); overflow: hidden; }
.bar div { height: 100%; background: var(--accent); transition: width 0.3s; }
.bar.indeterminate div { animation: slide 1.2s ease-in-out infinite; }
@keyframes slide { from { transform: translateX(-100%); } to { transform: translateX(340%); } }
h2 { font-size: 1.05rem; margin: 0; }
.small { font-size: 0.8rem; }
.done h2 { font-size: 1.05rem; }
</style>
