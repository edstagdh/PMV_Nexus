<script setup>
// 3.15.0 "Choose photos": every photo ThePornDB, FansDB and StashDB have for a performer; pick up
// to 10 and the part of each to show (the frame is 2:3). Once saved, the app's automatic choice
// leaves this performer alone; "Back to automatic" returns to it. The pictures come through the
// server by id (it only fetches the addresses the sites list for this performer).
// Backend: library_mixins/photo_picks.py. 3.16.0: the pictures fetched to choose from are deleted
// on the server when the dialog closes; saving deletes the photos the app had chosen by itself.
import { t } from "../lib/i18n.js";
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from "vue";
import ModalDialog from "./ModalDialog.vue";
import Icon from "./Icon.vue";
import { api } from "../lib/api.js";
import { toast } from "../stores/toast.js";
import { askConfirm } from "../stores/confirm.js";

const props = defineProps({ performerId: { type: String, required: true }, name: String });
const emit = defineEmits(["close", "changed"]);
const SITE_NAMES = { tpdb: "ThePornDB", fansdb: "FansDB", stashdb: "StashDB", pmvstash: "PMVStash", babepedia: "Babepedia" };  // i18n-ignore: site names
const VERDICTS = { wide: t("Landscape"), same: t("Same as another"), faces: t("Two or more faces"), failed: t("Couldn't be downloaded") };

const data = ref(null);
const error = ref("");
const saving = ref(false);
const picks = ref([]);            // [{ id, crop: [x, y, w, h] | null }]
const sizes = ref({});            // id -> [natural width, height] (once its picture loaded)
const broken = ref(new Set());    // pictures the server couldn't get
const noIcon = ref(new Set());
const editing = ref(null);        // the pick whose crop is being adjusted
const src = (id) => `/api/performers/${props.performerId}/photo-choices/${id}`;
const max = computed(() => data.value?.max || 10);
const pickedAt = (id) => picks.value.findIndex((p) => p.id === id);

onBeforeUnmount(() => {   // 3.16.0: nothing left behind on the server
  api(`/api/performers/${props.performerId}/photo-choices/cache`, { method: "DELETE" }).catch(() => {});
});
onMounted(async () => {
  try {
    data.value = await api(`/api/performers/${props.performerId}/photo-choices`);
    picks.value = (data.value.picks || []).map((p) => ({ id: p.id, crop: p.crop || null }));
  } catch (err) { error.value = err.message || t("Could not load the photos"); }
});

// the biggest 2:3 part in the middle (what the server takes without a crop)
function middle([W, H]) {
  const fh = Math.min(H, W * 1.5), fw = fh * 2 / 3;
  return [(W - fw) / 2 / W, (H - fh) / 2 / H, fw / W, fh / H];
}
function loaded(id, e) { sizes.value = { ...sizes.value, [id]: [e.target.naturalWidth, e.target.naturalHeight] }; }
function toggle(c) {
  const at = pickedAt(c.id);
  if (at >= 0) { picks.value.splice(at, 1); if (editing.value?.id === c.id) editing.value = null; return; }
  if (broken.value.has(c.id)) return;
  if (picks.value.length >= max.value) { toast(t("{n} photos at most -- remove one first", { n: max.value }), { type: "error" }); return; }
  picks.value.push({ id: c.id, crop: null });
}
function move(n, step) {
  const to = n + step;
  if (to < 0 || to >= picks.value.length) return;
  const list = [...picks.value];
  [list[n], list[to]] = [list[to], list[n]];
  picks.value = list;
}
// a pick's preview: the chosen part of the picture filling a 2:3 box
function previewStyle(p) {
  const size = sizes.value[p.id];
  const [x, y, w, h] = p.crop || (size ? middle(size) : [0, 0, 1, 1]);
  return { width: `${100 / w}%`, height: `${100 / h}%`, left: `${(-x / w) * 100}%`, top: `${(-y / h) * 100}%` };
}

// ---- the crop: a 2:3 frame over the whole picture, dragged into place, resized with the slider / wheel / + and -
const frame = ref(null);   // the picture's box (for pointer maths)
let drag = null;
const cropper = ref(null);
function startEdit(p) {
  const opening = editing.value?.id !== p.id;
  editing.value = p;
  if (!p.crop && sizes.value[p.id]) p.crop = middle(sizes.value[p.id]);
  if (opening) nextTick(() => cropper.value?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
}
const scale = computed(() => {
  const p = editing.value, size = p && sizes.value[p.id];
  if (!p?.crop || !size) return 1;
  return (p.crop[3] * size[1]) / Math.min(size[1], size[0] * 1.5);
});
function setCrop(cx, cy, s) {   // centre (parts of the picture) and size (1 = as big as fits)
  const p = editing.value, size = p && sizes.value[p.id];
  if (!size) return;
  const [W, H] = size;
  const fh = Math.max(0.1, Math.min(1, s)) * Math.min(H, W * 1.5), fw = fh * 2 / 3;
  const w = fw / W, h = fh / H;
  const x = Math.min(Math.max(cx - w / 2, 0), 1 - w), y = Math.min(Math.max(cy - h / 2, 0), 1 - h);
  p.crop = [x, y, w, h].map((v) => Math.round(v * 10000) / 10000);
}
function cropLoaded(e) { loaded(editing.value.id, e); if (!editing.value.crop) startEdit(editing.value); }
const centre = () => { const [x, y, w, h] = editing.value.crop; return [x + w / 2, y + h / 2]; };
function resize(s) { const [cx, cy] = centre(); setCrop(cx, cy, s); }
function down(e) {
  if (!editing.value?.crop || e.button > 0) return;
  const [cx, cy] = centre();
  drag = { id: e.pointerId, x: e.clientX, y: e.clientY, cx, cy };
  e.currentTarget.setPointerCapture?.(e.pointerId);
}
function dragMove(e) {
  if (!drag || e.pointerId !== drag.id) return;
  const r = frame.value.getBoundingClientRect();
  setCrop(drag.cx + (e.clientX - drag.x) / r.width, drag.cy + (e.clientY - drag.y) / r.height, scale.value);
}
function up(e) { if (drag && e.pointerId === drag.id) drag = null; }
function wheel(e) { if (editing.value?.crop) { e.preventDefault(); resize(scale.value * (e.deltaY > 0 ? 1.05 : 0.95)); } }
function key(e) {
  if (!editing.value?.crop) return;
  const [cx, cy] = centre(), step = e.shiftKey ? 0.05 : 0.01;
  const moves = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
  if (moves[e.key]) { e.preventDefault(); setCrop(cx + moves[e.key][0], cy + moves[e.key][1], scale.value); }
  else if (e.key === "+" || e.key === "=") { e.preventDefault(); resize(scale.value * 1.05); }
  else if (e.key === "-") { e.preventDefault(); resize(scale.value * 0.95); }
}
const frameStyle = computed(() => {
  const c = editing.value?.crop;
  return c ? { left: `${c[0] * 100}%`, top: `${c[1] * 100}%`, width: `${c[2] * 100}%`, height: `${c[3] * 100}%` } : null;
});

async function save() {
  saving.value = true;
  try {
    await api(`/api/performers/${props.performerId}/photo-choices`, { method: "POST", body: { picks: picks.value } });
    toast(t("Photos saved"), { type: "success" });
    emit("changed");
    emit("close");
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { saving.value = false; }
}
async function automatic() {
  if (!(await askConfirm(t("Show the photos the app chooses again? The photos you chose are removed, and the app gets its own again (on Tasks)."), { ok: t("Back to automatic") }))) return;
  saving.value = true;
  try {
    await api(`/api/performers/${props.performerId}/photo-choices`, { method: "DELETE" });
    emit("changed");
    emit("close");
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { saving.value = false; }
}
</script>

<template>
  <ModalDialog :title="$t('Choose photos of {name}', { name: name || '' })" width="60rem" @close="emit('close')">
    <p v-if="error" class="muted">{{ error }}</p>
    <div v-else-if="!data" class="skeleton" style="height: 12rem" />
    <template v-else>
      <p class="muted small intro">{{ $t("Pick up to {n} photos from the sites, in the order to show them, and the part of each to show. Once saved, the app no longer changes this performer's photos, and the ones it had chosen by itself are deleted. Your own photos stay as they are.", { n: max }) }}</p>

      <h4 class="sub">{{ $t("Chosen ({n} of {max})", { n: picks.length, max }) }}</h4>
      <p v-if="!picks.length" class="muted small">{{ $t("Nothing chosen yet — click photos below.") }}</p>
      <ol v-else class="picked">
        <li v-for="(p, n) in picks" :key="p.id" :class="{ on: editing?.id === p.id }">
          <button type="button" class="frame2x3" :title="$t('Adjust the part shown')" @click="startEdit(p)">
            <img :src="src(p.id)" alt="" :style="previewStyle(p)" @load="loaded(p.id, $event)">
            <span class="num">{{ n + 1 }}</span>
          </button>
          <div class="acts">
            <button class="btn btn-ghost btn-sm btn-icon" :disabled="n === 0" :aria-label="$t('Move earlier')" @click="move(n, -1)"><Icon name="left" :size="14" /></button>
            <button class="btn btn-ghost btn-sm btn-icon" :aria-label="$t('Adjust the part shown')" @click="startEdit(p)"><Icon name="edit" :size="14" /></button>
            <button class="btn btn-ghost btn-sm btn-icon" :aria-label="$t('Remove from the chosen')" @click="toggle(p)"><Icon name="x" :size="14" /></button>
            <button class="btn btn-ghost btn-sm btn-icon" :disabled="n === picks.length - 1" :aria-label="$t('Move later')" @click="move(n, 1)"><Icon name="right" :size="14" /></button>
          </div>
        </li>
      </ol>

      <section v-if="editing" ref="cropper" class="cropper">
        <div class="crop-head">
          <h4 class="sub">{{ $t("Part shown of photo {n}", { n: pickedAt(editing.id) + 1 }) }}</h4>
          <button class="btn btn-sm btn-primary" @click="editing = null"><Icon name="check" :size="14" />{{ $t("Done") }}</button>
        </div>
        <p class="muted small">{{ $t("Drag the frame; the slider or the mouse wheel changes its size. Arrow keys move it, + and − resize.") }}</p>
        <div class="crop-stage">
          <div ref="frame" class="crop-pic" tabindex="0" :aria-label="$t('Part shown')" @wheel="wheel" @keydown="key">
            <img :src="src(editing.id)" alt="" draggable="false" @load="cropLoaded">
            <div v-if="frameStyle" class="crop-frame" :style="frameStyle"
                 @pointerdown="down" @pointermove="dragMove" @pointerup="up" @pointercancel="up" />
          </div>
        </div>
        <label class="size">{{ $t("Size") }}
          <input type="range" min="0.1" max="1" step="0.01" :value="scale" @input="resize(+$event.target.value)">
        </label>
      </section>

      <h4 class="sub">{{ $t("The sites' photos ({n})", { n: data.choices.length }) }}</h4>
      <p v-if="!data.choices.length" class="muted small">{{ $t("The sites have no photos of this performer (link them to ThePornDB, FansDB, StashDB or PMVStash first).") }}</p>
      <ul v-else class="choices">
        <li v-for="c in data.choices" :key="c.id">
          <button type="button" class="choice" :class="{ picked: pickedAt(c.id) >= 0, broken: broken.has(c.id) }"
                  :aria-pressed="pickedAt(c.id) >= 0" :disabled="broken.has(c.id) && pickedAt(c.id) < 0" @click="toggle(c)">
            <img :src="src(c.id)" alt="" loading="lazy" @load="loaded(c.id, $event)" @error="broken = new Set([...broken, c.id])">
            <span class="site" :title="$t('From {site}', { site: SITE_NAMES[c.source] || c.source })">
              <img v-if="!noIcon.has(c.source)" :src="`/api/performers/site-icon/${c.source}`" alt="" @error="noIcon = new Set([...noIcon, c.source])">
              <span v-else>{{ SITE_NAMES[c.source] || c.source }}</span>
            </span>
            <span v-if="pickedAt(c.id) >= 0" class="num">{{ pickedAt(c.id) + 1 }}</span>
            <span v-if="broken.has(c.id)" class="note">{{ $t("Couldn't be fetched") }}</span>
            <span v-else-if="VERDICTS[c.verdict]" class="note">{{ VERDICTS[c.verdict] }}</span>
            <span v-if="sizes[c.id]" class="dims">{{ sizes[c.id][0] }} × {{ sizes[c.id][1] }}</span>
          </button>
        </li>
      </ul>
    </template>
    <template #footer>
      <button v-if="data?.chosen" class="btn btn-ghost auto" :disabled="saving" @click="automatic">{{ $t("Back to automatic") }}</button>
      <button class="btn" :disabled="saving" @click="emit('close')">{{ $t("Cancel") }}</button>
      <button class="btn btn-primary" :disabled="saving || !picks.length" @click="save">{{ saving ? $t("Saving…") : $t("Save") }}</button>
    </template>
  </ModalDialog>
</template>

<style scoped>
.intro { margin: 0 0 0.75rem; max-width: 48rem; }
.small { font-size: 0.8rem; }
.sub { font-size: 0.85rem; margin: 0.75rem 0 0.5rem; }
.picked { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(6.5rem, 1fr)); gap: 0.6rem; }
.picked li { display: flex; flex-direction: column; gap: 0.25rem; }
.picked li.on .frame2x3 { outline: 2px solid var(--accent); outline-offset: 2px; }
.frame2x3 { position: relative; width: 100%; aspect-ratio: 2 / 3; overflow: hidden; border-radius: var(--radius); background: #0d0d10; padding: 0; border: 0; cursor: pointer; display: block; }
.frame2x3 img { position: absolute; max-width: none; display: block; }
.acts { display: flex; justify-content: space-between; }
.acts .btn-icon { width: 1.6rem; }
.num { position: absolute; top: 0.3rem; inset-inline-end: 0.3rem; min-width: 1.4rem; height: 1.4rem; border-radius: 999px; background: var(--accent); color: #fff;
  font-size: 0.72rem; font-weight: 700; display: grid; place-items: center; padding: 0 0.3rem; }
.choices { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(7.5rem, 1fr)); gap: 0.6rem; }
.choice { position: relative; width: 100%; aspect-ratio: 2 / 3; padding: 0; border: 2px solid transparent; border-radius: var(--radius); background: #0d0d10; cursor: pointer; overflow: hidden; display: block; }
.choice > img { width: 100%; height: 100%; object-fit: contain; display: block; }
.choice.picked { border-color: var(--accent); }
.choice.broken { cursor: not-allowed; opacity: 0.5; }
.choice:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.site { position: absolute; top: 0.3rem; inset-inline-start: 0.3rem; display: inline-flex; align-items: center; height: 1.4rem; min-width: 1.4rem; padding: 0.15rem;
  border-radius: 0.35rem; background: rgb(0 0 0 / 0.55); color: #fff; font-size: 0.65rem; font-weight: 650; }
.site img { width: 1.05rem; height: 1.05rem; display: block; border-radius: 0.2rem; }
.site span { padding: 0 0.2rem; }
.note, .dims { position: absolute; inset-inline: 0.3rem; font-size: 0.66rem; color: #fff; background: rgb(0 0 0 / 0.6); border-radius: 0.3rem; padding: 0.1rem 0.3rem; text-align: center; }
.note { bottom: 1.55rem; }
.dims { bottom: 0.3rem; opacity: 0.8; }
.cropper { margin-top: 0.75rem; padding: 0.75rem; border: 1px solid var(--border); border-radius: var(--radius-lg); background: var(--panel-2); }
.crop-head { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; }
.crop-head .sub { margin: 0; }
.crop-stage { display: flex; justify-content: center; margin: 0.5rem 0; }
.crop-pic { position: relative; display: inline-block; max-width: 100%; overflow: hidden; touch-action: none; user-select: none; line-height: 0; }
.crop-pic:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.crop-pic > img { max-width: 100%; max-height: 55vh; display: block; -webkit-user-drag: none; }
.crop-frame { position: absolute; box-shadow: 0 0 0 9999px rgb(0 0 0 / 0.55); outline: 2px solid #fff; cursor: move; touch-action: none; }
.size { display: flex; align-items: center; gap: 0.6rem; font-size: 0.8rem; }
.size input { flex: 1; max-width: 20rem; }
.auto { margin-inline-end: auto; }
</style>
