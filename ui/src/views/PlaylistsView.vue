<script setup>
import { t } from "../lib/i18n.js";
import PlaylistCover from "../components/playlists/PlaylistCover.vue";
import CoverDialog from "../components/playlists/CoverDialog.vue";
// Playlists: your own (private or public) and the public ones of other users.
// 3.17.0: ▶ plays one from here (in order or shuffled: My Settings -> Video page), ⋮ has its
// options, the cover shows 4 random videos of it, the badge its total length.
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import { useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
import ActionMenu from "../components/ActionMenu.vue";
import PlaylistEditDialog from "../components/dialogs/PlaylistEditDialog.vue";
import { api } from "../lib/api.js";
import { formatDuration } from "../lib/format.js";
import { onLibraryChange } from "../stores/live.js";
import { playPlaylist } from "../stores/player.js";
import { session } from "../stores/session.js";
import { askConfirm } from "../stores/confirm.js";
import { toast } from "../stores/toast.js";

const router = useRouter();
const playlists = ref(null);
const error = ref("");
const creating = ref(false);
const editing = ref(null);    // a playlist (with its videos) for Edit / Cover
const covering = ref(null);
const busy = ref("");

async function load() {
  try {
    const fresh = (await api("/api/playlists")).playlists;
    // the random covers stay the same while a playlist's videos don't change
    const before = Object.fromEntries((playlists.value || []).map((p) => [p.id, p]));
    for (const p of fresh) {
      const old = before[p.id];
      if (old && old.item_count === p.item_count && old.total_seconds === p.total_seconds) p.cover_ids = old.cover_ids;
    }
    playlists.value = fresh;
    error.value = "";
  } catch (err) { error.value = err.message || t("Could not load the playlists"); }
}
async function full(p) { return api(`/api/playlists/${encodeURIComponent(p.id)}`); }
async function play(p, shuffle = session.prefs.playlistPlay === "shuffle") {
  if (!p.item_count) { toast(t("This playlist is empty"), { type: "warning" }); return; }
  busy.value = p.id;
  try { playPlaylist(await full(p), { shuffle }); }
  catch (err) { toast(err.message || t("Could not load the playlist"), { type: "error" }); }
  finally { busy.value = ""; }
}
async function openDialog(p, which) {
  try { (which === "edit" ? editing : covering).value = await full(p); }
  catch (err) { toast(err.message || t("Could not load the playlist"), { type: "error" }); }
}
async function remove(p) {
  if (!(await askConfirm(t("Delete the playlist “{name}”? The videos themselves stay in the library.", { name: p.name }), { ok: t("Delete"), danger: true }))) return;
  try { await api(`/api/playlists/${p.id}`, { method: "DELETE" }); toast(t("Playlist deleted")); load(); }
  catch (err) { toast(err.message || t("Could not delete it"), { type: "error" }); }
}
const shuffleFirst = computed(() => session.prefs.playlistPlay === "shuffle");
function menu(p) {
  const out = [
    { key: "order", label: t("Play in order"), icon: "play", run: () => play(p, false) },
    { key: "shuffle", label: t("Play shuffled"), icon: "shuffle", run: () => play(p, true) },
    { key: "open", label: t("Open the playlist"), icon: "playlist", run: () => router.push({ name: "playlist", params: { id: p.id } }) },
  ];
  if (p.can_edit) {
    out.push({ key: "edit", label: t("Edit name and details…"), icon: "edit", divider: true, run: () => openDialog(p, "edit") });
    out.push({ key: "cover", label: t("Cover…"), icon: "image", run: () => openDialog(p, "cover") });
    if (!p.system) out.push({ key: "delete", label: t("Delete"), icon: "trash", danger: true, run: () => remove(p) });
  }
  return out;
}
const lengthOf = (p) => (p.total_seconds ? formatDuration(p.total_seconds) : "");
onMounted(load);
const stop = onLibraryChange((changed) => { if (!changed || changed.some((id) => id.startsWith("playlist:"))) load(); });
onBeforeUnmount(stop);

const mine = computed(() => (playlists.value || []).filter((p) => p.mine));
const others = computed(() => (playlists.value || []).filter((p) => !p.mine));
function created(p) { creating.value = false; router.push({ name: "playlist", params: { id: p.id } }); }
function saved() { editing.value = null; load(); }
</script>

<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1>{{ $t("Playlists") }}</h1>
        <p><Tx msg="Collect videos to play in a row. Add a video from its ⋮ menu, or everything in a library view with the {b1} button next to the filters — which can also keep the view as a {em1} playlist that fills itself."><template #b1><strong>{{ $t("Playlist") }}</strong></template><template #em1><em>{{ $t("smart") }}</em></template></Tx></p>
      </div>
      <button class="btn btn-primary btn-sm" @click="creating = true"><Icon name="plus" />{{ $t("New playlist") }}</button>
    </header>

    <p v-if="error" class="error-text">{{ error }}</p>
    <div v-else-if="!playlists" class="grid"><div v-for="n in 4" :key="n" class="skeleton" style="aspect-ratio: 16 / 11; border-radius: var(--radius-lg)" /></div>
    <template v-else>
      <section>
        <h2 class="sec">{{ $t("Your playlists") }}</h2>
        <div v-if="mine.length" class="grid">
          <article v-for="p in mine" :key="p.id" class="pl card">
            <RouterLink :to="{ name: 'playlist', params: { id: p.id } }" class="pl-link">
              <PlaylistCover :playlist="p">
                <span class="count">{{ $tn("{n} video", "{n} videos", p.item_count) }}</span>
                <span v-if="lengthOf(p)" class="length" :title="$t('All its videos together')">{{ lengthOf(p) }}</span>
              </PlaylistCover>
            </RouterLink>
            <div class="info">
              <RouterLink :to="{ name: 'playlist', params: { id: p.id } }" class="name"><Icon v-if="p.system === 'favorites'" name="heart" :size="14" class="fav-icon" />{{ p.name }}</RouterLink>
              <span class="tools">
                <button class="btn btn-ghost btn-icon btn-sm" :disabled="busy === p.id || !p.item_count"
                        :title="shuffleFirst ? $t('Play it shuffled') : $t('Play it')" @click="play(p)"><Icon :name="shuffleFirst ? 'shuffle' : 'play'" :size="16" /></button>
                <ActionMenu :list="menu(p)" />
              </span>
              <span class="pills">
                <span v-if="p.kind === 'smart'" class="pill pill-accent" :title="$t('Filled by a filter')">{{ $t("Smart") }}</span>
                <span class="pill" :class="{ 'pill-ok': p.visibility === 'public' }">{{ p.visibility === "public" ? $t("Public") : $t("Private") }}</span>
              </span>
            </div>
          </article>
        </div>
        <div v-else class="card empty small-empty"><div class="empty-icon">🎶</div><p><Tx msg="No playlists yet. Make one with {b1}."><template #b1><strong>{{ $t("New playlist") }}</strong></template></Tx></p></div>
      </section>

      <section v-if="others.length">
        <h2 class="sec">{{ $t("Public playlists from other users") }}</h2>
        <div class="grid">
          <article v-for="p in others" :key="p.id" class="pl card">
            <RouterLink :to="{ name: 'playlist', params: { id: p.id } }" class="pl-link">
              <PlaylistCover :playlist="p">
                <span class="count">{{ $tn("{n} video", "{n} videos", p.item_count) }}</span>
                <span v-if="lengthOf(p)" class="length" :title="$t('All its videos together')">{{ lengthOf(p) }}</span>
              </PlaylistCover>
            </RouterLink>
            <div class="info">
              <RouterLink :to="{ name: 'playlist', params: { id: p.id } }" class="name">{{ p.name }}</RouterLink>
              <span class="tools">
                <button class="btn btn-ghost btn-icon btn-sm" :disabled="busy === p.id || !p.item_count"
                        :title="shuffleFirst ? $t('Play it shuffled') : $t('Play it')" @click="play(p)"><Icon :name="shuffleFirst ? 'shuffle' : 'play'" :size="16" /></button>
                <ActionMenu :list="menu(p)" />
              </span>
              <span class="pills">
                <span v-if="p.kind === 'smart'" class="pill pill-accent">{{ $t("Smart") }}</span>
                <span class="muted small">{{ $t("by {name}", { name: p.owner }) }}</span>
              </span>
            </div>
          </article>
        </div>
      </section>
    </template>

    <PlaylistEditDialog v-if="creating" @close="creating = false" @saved="created" />
    <PlaylistEditDialog v-if="editing" :playlist="editing" @close="editing = null" @saved="saved" />
    <CoverDialog v-if="covering" :playlist="covering" @close="covering = null" @changed="load" />
  </div>
</template>

<style scoped>
.sec { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-dim); margin: 0.25rem 0 0.75rem; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr)); gap: 1rem; }
.pl { overflow: hidden; color: var(--text); transition: border-color 0.15s; display: flex; flex-direction: column; }
.pl:hover { border-color: var(--accent); }
.pl-link { display: block; text-decoration: none; }
.cover { position: relative; aspect-ratio: 16 / 9; background: var(--thumb-bg); display: grid; overflow: hidden; }
.cover.n2, .cover.n3, .cover.n4 { grid-template-columns: 1fr 1fr; }
.cover.n3 img:first-child { grid-row: span 2; }
.cover.n4 { grid-template-rows: 1fr 1fr; }
.cover img { width: 100%; height: 100%; object-fit: cover; min-height: 0; }
.cover.n2 { grid-template-rows: 1fr; }
.empty-cover { display: grid; place-items: center; color: var(--text-dim); }
.count { position: absolute; inset-inline-end: 0.375rem; bottom: 0.375rem; padding: 0.1rem 0.45rem; border-radius: 0.25rem; background: rgba(0, 0, 0, 0.75); color: #fff; font-size: 0.72rem; font-weight: 700; }
.length { position: absolute; inset-inline-start: 0.375rem; bottom: 0.375rem; padding: 0.1rem 0.45rem; border-radius: 0.25rem; background: rgba(0, 0, 0, 0.75); color: #fff; font-size: 0.72rem; font-weight: 700; font-variant-numeric: tabular-nums; unicode-bidi: isolate; direction: ltr; }
.info { padding: 0.5rem 0.5rem 0.625rem 0.75rem; display: grid; grid-template-columns: 1fr auto; align-items: center; gap: 0.3rem 0.25rem; }
.name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 700; color: var(--text); text-decoration: none; min-width: 0; display: flex; align-items: center; }
.name:hover { color: var(--accent); }
.tools { display: flex; align-items: center; gap: 0.125rem; }
.pills { grid-column: 1 / -1; }
.fav-icon { color: var(--accent); fill: currentColor; margin-inline-end: 0.3rem; vertical-align: -2px; }
.pills { display: flex; gap: 0.375rem; align-items: center; }
.small { font-size: 0.76rem; }
.small-empty { padding: 1.5rem; }
</style>
