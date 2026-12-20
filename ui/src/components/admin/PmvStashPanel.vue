<script setup>
// Management -> Maintenance -> PMVStash (3.17.7, backend/library_mixins/scene_matching.py): how
// many videos are matched with a PMVStash scene, the ones to review (more than one scene, or the
// link and hash disagree) and the matches that aren't exact (looked at: "Looks right" / "Undo").
// "Match now" runs the Scheduler job "Match videos with PMVStash"; "Look again" also the ones not
// found or waiting for a pick.
import { t, formatNumber } from "../../lib/i18n.js";
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import { RouterLink } from "vue-router";
import Icon from "../Icon.vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import { hasPermission, isAdmin } from "../../stores/session.js";
import SceneDraftDialog from "../scenes/SceneDraftDialog.vue";
import { formatDateTime } from "../../lib/format.js";
import { onLibraryChange } from "../../stores/live.js";

const SITE = "PMVStash";   // i18n-ignore: site name
const info = ref(null);
const busy = ref("");
const canEdit = hasPermission("videos.edit");
const drafting = ref(null);   // 4.2.0: { id, title } -- Submit to PMVStash…
async function load() { try { info.value = await api("/api/maintenance/scenes"); } catch { /* shown as "…" */ } }
onMounted(load);
const stop = onLibraryChange((c) => { if (!c || c.includes("scenes")) load(); });
const timer = setInterval(() => { if (info.value?.running) load(); }, 5000);
onBeforeUnmount(() => { stop(); clearInterval(timer); });

const counts = computed(() => info.value?.counts || {});
const line = computed(() => [
  t("{n} matched", { n: formatNumber(counts.value.linked || 0) }),
  t("{n} to review", { n: formatNumber(counts.value.review || 0) }),
  t("{n} not found", { n: formatNumber(counts.value.none || 0) }),
  t("{n} undone", { n: formatNumber(counts.value.unlinked || 0) }),
  t("{n} not looked up yet", { n: formatNumber(counts.value.unchecked || 0) }),
].join(" · "));

async function run(again) {
  busy.value = again ? "again" : "run";
  try {
    await api("/api/maintenance/scenes/match", { method: "POST", body: { again } });
    toast(t("Matching videos with PMVStash — follow it on Tasks"), { type: "success" });
    setTimeout(load, 1500);
  } catch (err) { toast(err.message || t("Couldn't start it"), { type: "error" }); }
  finally { busy.value = ""; }
}
async function act(v, path, ok) {
  busy.value = v.id + path;
  try { await api(`/api/library/${encodeURIComponent(v.id)}/scene/${path}`, { method: "POST" }); toast(ok, { type: "success" }); await load(); }
  catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}
const how = (v) => [v.matched_by === "link" ? t("by link") : t("by hash"),
  v.distance ? t("hash differs by {n} bits", { n: v.distance }) : "",
  v.duration_diff > 1 ? t("length differs by {s} s", { s: v.duration_diff }) : v.duration_diff == null ? t("length unknown") : ""].filter(Boolean).join(" · ");
</script>

<template>
  <section class="card block">
    <div class="block-head">
      <div>
        <h2>{{ SITE }}</h2>
        <p class="muted small">{{ $t("Matches your videos with PMVStash scenes — by their PMVHaven link, or by a perceptual hash with one scene and the same length — and adds the scene's tags and performers (not the ones you removed by hand), fills an empty title, date, description or creator, and links the performers to their PMVStash profiles. Daily in the Scheduler; picking a scene by title is on each video's page.") }}</p>
        <p v-if="info && !info.configured" class="muted small">{{ $t("Add a PMVStash API key in Server Settings → Credentials first.") }}</p>
        <p v-else class="small">{{ info ? line : "…" }}</p>
      </div>
      <div class="bar">
        <button class="btn btn-sm" :disabled="!!busy || !info?.configured || info?.running" @click="run(false)"><Icon name="search" />{{ info?.running ? $t("Matching…") : $t("Match now") }}</button>
        <button class="btn btn-ghost btn-sm" :disabled="!!busy || !info?.configured || info?.running" :title="$t('Also the videos not found before and the ones waiting for a pick')" @click="run(true)">{{ $t("Look again") }}</button>
      </div>
    </div>
    <details v-if="info?.inexact_total" class="list" open>
      <summary class="small">{{ $t("Not exact — check these ({n})", { n: formatNumber(info.inexact_total) }) }}</summary>
      <ul>
        <li v-for="v in info.inexact" :key="v.id">
          <span class="txt"><RouterLink :to="{ name: 'video', params: { id: v.id } }">{{ v.title }}</RouterLink>
            → <a v-if="v.scene.url" :href="v.scene.url" target="_blank" rel="noopener noreferrer">{{ v.scene.title || v.scene.id }}</a>
            <span class="muted small how">{{ how(v) }}</span></span>
          <span v-if="canEdit" class="acts">
            <button class="btn btn-sm btn-primary" :disabled="!!busy" @click="act(v, 'confirm', $t('Marked as right'))">{{ $t("Looks right") }}</button>
            <button class="btn btn-sm" :disabled="!!busy" @click="act(v, 'unlink', $t('Match undone'))">{{ $t("Undo") }}</button>
          </span>
        </li>
      </ul>
    </details>
    <!-- 4.2.0: not found -- one at a time, by hand -->
    <details v-if="info?.none_total" class="list">
      <summary class="small">{{ $t("Not found ({n})", { n: formatNumber(info.none_total) }) }}<template v-if="info.contribute && isAdmin()"> — {{ $t("send one to {site} as a draft", { site: SITE }) }}</template></summary>
      <ul>
        <li v-for="v in info.none" :key="v.id">
          <span class="txt"><RouterLink :to="{ name: 'video', params: { id: v.id } }">{{ v.title }}</RouterLink>
            <span v-if="v.checked_at" class="muted small how">{{ $t("looked {time}", { time: formatDateTime(v.checked_at) }) }}</span>
            <span v-if="v.draft" class="muted small how">· {{ $t("draft sent") }}</span></span>
          <button v-if="info.contribute && isAdmin()" class="btn btn-sm" @click="drafting = v">{{ $t("Submit to {site}…", { site: SITE }) }}</button>
        </li>
      </ul>
      <p v-if="info.none_total > info.none.length" class="muted small">{{ $t("The first {n} are shown.", { n: formatNumber(info.none.length) }) }}</p>
    </details>
    <SceneDraftDialog v-if="drafting" :id="drafting.id" :title="drafting.title" @close="drafting = null" @done="load" />
    <details v-if="info?.review_total" class="list">
      <summary class="small">{{ $t("To review ({n}) — pick the scene on the video's page", { n: formatNumber(info.review_total) }) }}</summary>
      <ul>
        <li v-for="v in info.review" :key="v.id"><RouterLink :to="{ name: 'video', params: { id: v.id } }">{{ v.title }}</RouterLink>
          <span class="muted small how">{{ $tn("{n} scene", "{n} scenes", v.candidates) }}</span></li>
      </ul>
    </details>
  </section>
</template>

<style scoped>
.list ul { list-style: none; margin: 0.5rem 0 0; padding: 0; display: flex; flex-direction: column; gap: 0.375rem; max-height: 24rem; overflow: auto; }
.list li { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; font-size: 0.875rem; }
.txt { flex: 1; min-width: 0; }
.how { margin-left: 0.5rem; }
.acts { display: flex; gap: 0.375rem; }
.small { font-size: 0.76rem; }
.list > summary { cursor: pointer; margin-top: 0.5rem; }
</style>
