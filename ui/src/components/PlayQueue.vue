<script setup>
// The playlist being played (stores/player.js), shown beside the video:
// what's next, and Previous / Next / Shuffle / Repeat / Autoplay. 3.17.0: folds to its
// header, the buttons and what's next (remembered: My Settings, queueCollapsed).
import { computed, ref, watch, nextTick } from "vue";
import { RouterLink } from "vue-router";
import Icon from "./Icon.vue";
import VideoThumb from "./VideoThumb.vue";
import { creatorText } from "../lib/creators.js";
import { session, savePref } from "../stores/session.js";
import {
  player, queueNext, queuePrev, playQueueItem, toggleShuffle, toggleRepeat, toggleQueueAutoplay, clearQueue, dropFromQueue,
} from "../stores/player.js";
import { api } from "../lib/api.js";
import { toast } from "../stores/toast.js";
import { t } from "../lib/i18n.js";
import { loadFavorites } from "../stores/favorites.js";

const q = computed(() => player.queue);
const list = ref(null);
async function removeRow(item) {
  try {
    await api(`/api/playlists/${q.value.playlistId}/items/remove`, { method: "POST", body: { item_ids: [item.id] } });
    dropFromQueue(item.id);
    loadFavorites(true);
    toast(t("Removed from {name}", { name: q.value.name }));
  } catch (err) { toast(err.message || t("Could not remove it"), { type: "error" }); }
}
const folded = computed(() => session.prefs.queueCollapsed);
const upNext = computed(() => {
  const n = q.value ? q.value.index + 1 : 0;
  const id = q.value ? (q.value.order[n] ?? (q.value.repeat ? q.value.order[0] : null)) : null;
  return id ? q.value.items[id] : null;
});
const rows = computed(() => (q.value ? q.value.order.map((id, n) => ({ n, item: q.value.items[id] })).filter((r) => r.item) : []));

// Keep the current video in view inside the list.
watch(() => [q.value?.index, folded.value], async () => {
  await nextTick();
  list.value?.querySelector(".row.current")?.scrollIntoView({ block: "nearest" });
}, { immediate: true });
</script>

<template>
  <section v-if="q" class="queue card">
    <header class="head">
      <div class="name">
        <RouterLink :to="{ name: 'playlist', params: { id: q.playlistId } }" class="title">{{ q.name }}</RouterLink>
        <span class="muted small">{{ q.index + 1 }} / {{ q.order.length }}<template v-if="player.queueEnded"> {{ $t("· finished") }}</template></span>
      </div>
      <button class="btn btn-ghost btn-icon btn-sm fold" :class="{ folded }" :aria-expanded="!folded"
              :title="folded ? $t('Show the playlist') : $t('Fold the playlist up')" @click="savePref('queueCollapsed', !folded)"><Icon name="chevron" :size="15" /></button>
      <button class="btn btn-ghost btn-icon btn-sm" :title="$t('Stop playing this playlist')" @click="clearQueue"><Icon name="x" :size="15" /></button>
    </header>
    <div class="controls">
      <button class="btn btn-ghost btn-icon btn-sm" :title="$t('Previous')" @click="queuePrev"><Icon name="skipPrev" :size="15" /></button>
      <button class="btn btn-ghost btn-icon btn-sm" :title="$t('Next')" :disabled="q.index >= q.order.length - 1 && !q.repeat" @click="queueNext()"><Icon name="skipNext" :size="15" /></button>
      <span class="sep" />
      <button class="btn btn-ghost btn-sm toggle" :class="{ on: q.shuffle }" :aria-pressed="q.shuffle" :title="$t('Shuffle')" @click="toggleShuffle"><Icon name="shuffle" :size="15" />{{ $t("Shuffle") }}</button>
      <button class="btn btn-ghost btn-sm toggle" :class="{ on: q.repeat }" :aria-pressed="q.repeat" :title="$t('Start over after the last video')" @click="toggleRepeat"><Icon name="repeat" :size="15" />{{ $t("Repeat") }}</button>
      <button class="btn btn-ghost btn-sm toggle" :class="{ on: q.autoplay }" :aria-pressed="q.autoplay" :title="$t('Play the next video when one ends')" @click="toggleQueueAutoplay"><Icon name="play" :size="13" />{{ $t("Autoplay") }}</button>
    </div>
    <button v-if="folded && upNext" class="next-line" :title="upNext.title" @click="playQueueItem(upNext.id)">
      <span class="muted">{{ $t("Next:") }}</span> <span class="t1">{{ upNext.title || upNext.url }}</span>
    </button>
    <ol v-show="!folded" ref="list" class="list scroll-thin">
      <li v-for="r in rows" :key="r.item.id" class="row" :class="{ current: r.n === q.index }">
        <button class="row-btn" :title="r.item.title" @click="playQueueItem(r.item.id)">
          <span class="num muted">{{ r.n === q.index ? "▶" : r.n + 1 }}</span>
          <span class="thumb"><VideoThumb :item="r.item" compact /></span>
          <span class="text">
            <span class="t">{{ r.item.title || r.item.url }}</span>
            <span class="muted small">{{ creatorText(r.item) }}</span>
          </span>
        </button>
        <button v-if="q.canRemove && r.n !== q.index" class="btn btn-ghost btn-icon btn-sm rm" :title="$t('Remove from this playlist')"
                @click="removeRow(r.item)"><Icon name="x" :size="14" /></button>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.queue { display: flex; flex-direction: column; overflow: hidden; }
.head { display: flex; align-items: flex-start; gap: 0.5rem; padding-block: 0.75rem 0.25rem; padding-inline: 0.875rem 0.75rem; }
.name { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.title { font-weight: 700; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.small { font-size: 0.75rem; }
.controls { display: flex; flex-wrap: wrap; align-items: center; gap: 0.125rem; padding: 0 0.5rem 0.5rem; border-bottom: 1px solid var(--border); }
.sep { flex: 1; }
.fold :deep(svg) { transform: rotate(180deg); transition: transform 0.15s; }
.fold.folded :deep(svg) { transform: none; }
.next-line { display: flex; gap: 0.375rem; align-items: baseline; padding: 0.4rem 0.875rem 0.5rem; border: 0; background: none; color: var(--text); font: inherit; font-size: 0.8rem; text-align: start; cursor: pointer; min-width: 0; }
.next-line:hover .t1 { color: var(--accent); }
.t1 { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; font-weight: 600; }
.toggle { gap: 0.3rem; font-size: 0.75rem; padding: 0 0.45rem; color: var(--text-dim); }
.toggle.on { color: var(--accent); background: var(--accent-soft); }
.list { list-style: none; margin: 0; padding: 0.25rem; max-height: 22rem; overflow-y: auto; }
.row { display: flex; align-items: center; }
.rm { flex-shrink: 0; opacity: 0.5; }
.row:hover .rm, .rm:focus-visible { opacity: 1; }
.rm:hover { color: var(--danger); }
.row-btn { width: 100%; min-width: 0; display: flex; align-items: center; gap: 0.5rem; padding: 0.3rem; border: 0; border-radius: var(--radius-sm);
  background: none; color: var(--text); font: inherit; text-align: start; cursor: pointer; }
.row-btn:hover { background: var(--panel-2); }
.row.current .row-btn { background: var(--accent-soft); }
.num { width: 1.25rem; text-align: center; font-size: 0.72rem; flex-shrink: 0; }
.row.current .num { color: var(--accent); }
.thumb { width: 6.5rem; flex-shrink: 0; }
.text { min-width: 0; display: flex; flex-direction: column; }
.t { font-size: 0.8rem; font-weight: 600; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
</style>
