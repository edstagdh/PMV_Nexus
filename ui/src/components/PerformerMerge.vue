<script setup>
// Performer page -> "Merge into…" (3.17.8): this performer is someone you already have (another
// spelling, an alias the sites don't know). Every one of their names becomes the other
// performer's in every video, and is remembered for videos that come later
// (POST /api/names/merge-performer = Management -> Names merge, "Remember" on). Matched
// performers are listed first.
import { t } from "../lib/i18n.js";
import { ref, computed, onMounted } from "vue";
import Icon from "./Icon.vue";
import PerformerPlaceholder from "./PerformerPlaceholder.vue";
import { api } from "../lib/api.js";
import { askConfirm } from "../stores/confirm.js";
import { toast } from "../stores/toast.js";

const props = defineProps({ name: String, names: { type: Array, default: () => [] } });
const emit = defineEmits(["done"]);
const all = ref(null);
const q = ref("");
const busy = ref(false);
const own = computed(() => new Set([props.name, ...props.names].map((n) => String(n).toLowerCase())));
onMounted(async () => {
  try { all.value = (await api("/api/performers/browse")).performers; }
  catch (err) { toast(err.message || t("Could not load the performers"), { type: "error" }); all.value = []; }
});
const isMatched = (p) => p.matched ?? p.linked;
const list = computed(() => {
  const s = q.value.trim().toLowerCase();
  return (all.value || [])
    .filter((p) => !own.value.has(p.name.toLowerCase()) && (!s || p.name.toLowerCase().includes(s)))
    .sort((a, b) => (isMatched(b) - isMatched(a)) || (b.videos - a.videos))
    .slice(0, 30);
});
async function pick(p) {
  const ok = await askConfirm(t("Every video with “{name}” gets “{into}” instead, and videos that come later too. This can't be undone from here (Management → Names → remembered fixes stops it for later videos).", { name: props.name, into: p.name }),
    { title: t("Merge into {into}?", { into: p.name }), ok: t("Merge") });
  if (!ok) return;
  busy.value = true;
  try {
    const r = await api("/api/names/merge-performer", { method: "POST", body: { name: props.name, into: p.link || p.name } });
    toast(t("Merged into “{into}”: {n} videos changed", { into: r.into, n: r.videos }), { type: "success" });
    emit("done", r.into);
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = false; }
}
</script>

<template>
  <div class="merge card">
    <p class="muted small">{{ $t("Is this someone you already have? Pick them: all of this performer's names are merged into theirs.") }}</p>
    <input v-model="q" class="input" maxlength="100" :placeholder="$t('Search performers')" :aria-label="$t('Search performers')">
    <p v-if="!all" class="muted small">…</p>
    <ul v-else-if="list.length">
      <li v-for="p in list" :key="p.name">
        <span class="pic"><img v-if="p.photo" :src="p.photo" alt="" loading="lazy"><PerformerPlaceholder v-else :gender="p.gender" /></span>
        <span class="info"><strong>{{ p.name }}</strong>
          <span class="muted small">{{ $tn("{n} video", "{n} videos", p.videos) }}<template v-if="isMatched(p)"> · ✓ {{ $t("matched") }}</template></span></span>
        <button class="btn btn-sm btn-primary" :disabled="busy" @click="pick(p)"><Icon name="check" :size="14" />{{ $t("Merge into") }}</button>
      </li>
    </ul>
    <p v-else class="muted small">{{ $t("Nobody matches.") }}</p>
  </div>
</template>

<style scoped>
.merge { display: flex; flex-direction: column; gap: 0.5rem; padding: 0.75rem; margin-top: 0.75rem; }
.input { height: 2.25rem; }
ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.375rem; max-height: 22rem; overflow: auto; }
li { display: flex; align-items: center; gap: 0.625rem; padding: 0.25rem; border-bottom: 1px solid var(--border); }
.pic { width: 2.5rem; aspect-ratio: 2 / 3; border-radius: var(--radius-sm); overflow: hidden; flex-shrink: 0; background: var(--panel-2); display: block; }
.pic img { width: 100%; height: 100%; object-fit: cover; display: block; }
.info { flex: 1; min-width: 0; display: flex; flex-direction: column; font-size: 0.875rem; }
.small { font-size: 0.78rem; margin: 0; }
</style>
