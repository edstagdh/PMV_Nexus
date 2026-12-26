<script setup>
// Currently Playing (2.20.0, permission live.view): the videos someone is playing
// right now, so people see what others enjoy. Only the videos -- never who
// plays them, where they are in them or since when. Updates by itself.
import { t } from "../lib/i18n.js";
import { ref, onMounted, onBeforeUnmount } from "vue";
import VideoCard from "../components/VideoCard.vue";
import { api } from "../lib/api.js";
import { onLibraryChange } from "../stores/live.js";
import { formatDuration } from "../lib/format.js";

const items = ref(null);
const radar = ref([]);   // 4.5.0: Radar videos being played (for people who may see the Radar)
const error = ref("");
let busy = false;
let again = false;

async function load() {
  if (busy) { again = true; return; }
  busy = true;
  try {
    const data = await api("/api/now-playing");
    items.value = data.items;
    radar.value = data.radar || [];
    error.value = "";
  }
  catch (err) { error.value = err.message || t("Could not load what's playing"); }
  finally {
    busy = false;
    if (again) { again = false; load(); }
  }
}
onMounted(load);
const stopLive = onLibraryChange((changed) => { if (!changed || changed.includes("playing")) load(); });
const poll = setInterval(load, 30000); // in case a live update was missed
onBeforeUnmount(() => { stopLive(); clearInterval(poll); });
</script>

<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1>{{ $t("Currently Playing") }}</h1>
        <p>{{ $t("Videos being played right now — see what others are into. It updates by itself; it never shows who is watching, where they are in the video or since when.") }}</p>
      </div>
    </header>

    <p v-if="error" class="error-text">{{ error }}</p>
    <div v-else-if="!items" class="grid"><div v-for="n in 3" :key="n" class="skeleton" style="aspect-ratio: 16 / 12; border-radius: var(--radius-lg)" /></div>
    <template v-else-if="items.length || radar.length">
      <p class="count muted">{{ $tn("{n} video playing", "{n} videos playing", items.length + radar.length) }}</p>
      <TransitionGroup name="np" tag="div" class="grid">
        <div v-for="v in items" :key="v.id" class="np-item"><VideoCard :item="v" /></div>
        <a v-for="r in radar" :key="'radar:' + r.id" class="np-item radar-card card" :href="r.page" target="_blank" rel="noopener noreferrer"
           :title="$t('On PMVHaven (found by the Radar)')">
          <div class="rthumb"><img v-if="r.thumbnail" :src="r.thumbnail" alt="" loading="lazy" referrerpolicy="no-referrer" />
            <span class="rbadge">{{ $t("Radar") }}</span><span v-if="r.seconds" class="rdur">{{ formatDuration(r.seconds) }}</span></div>
          <div class="rtext"><div class="rtitle">{{ r.title || r.id }}</div>
            <div class="muted small">{{ [r.uploader, ...(r.stars || [])].filter(Boolean).join(" · ") }}</div></div>
        </a>
      </TransitionGroup>
    </template>
    <div v-else class="card empty"><div class="empty-icon">📺</div><p>{{ $t("Nothing is playing right now. Videos show up here as soon as someone plays one.") }}</p></div>
  </div>
</template>

<style scoped>
.count { margin: 0 0 0.75rem; font-size: 0.875rem; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(15.625rem, 1fr)); gap: 1.375rem 1rem; }
@media (max-width: 40rem) { .grid { grid-template-columns: repeat(auto-fill, minmax(min(100%, 13.75rem), 1fr)); } }
.radar-card { display: block; overflow: hidden; padding: 0; color: inherit; text-decoration: none; }
.radar-card:hover { text-decoration: none; border-color: var(--accent); }
.rthumb { position: relative; aspect-ratio: 16 / 9; background: var(--panel-2); }
.rthumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.rbadge, .rdur { position: absolute; padding: 0.1rem 0.45rem; border-radius: 999px; font-size: 0.72rem; font-weight: 700; background: rgb(0 0 0 / 0.7); color: #fff; }
.rbadge { top: 0.4rem; inset-inline-start: 0.4rem; background: var(--accent); }
.rdur { bottom: 0.4rem; inset-inline-end: 0.4rem; }
.rtext { padding: 0.6rem 0.75rem 0.75rem; }
.rtitle { font-weight: 600; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.small { font-size: 0.8rem; }
.np-enter-active, .np-leave-active { transition: opacity 0.3s, transform 0.3s; }
.np-enter-from, .np-leave-to { opacity: 0; transform: scale(0.97); }
.np-move { transition: transform 0.3s; }
</style>
