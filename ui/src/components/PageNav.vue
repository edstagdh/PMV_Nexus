<script setup>
import { computed, ref } from "vue";
import Icon from "./Icon.vue";

const props = defineProps({ page: Number, totalPages: Number });
const emit = defineEmits(["go"]);

// 1 … 4 5 [6] 7 8 … 40
const pages = computed(() => {
  const { page, totalPages: n } = props;
  const set = new Set([1, n, page - 2, page - 1, page, page + 1, page + 2].filter((p) => p >= 1 && p <= n));
  const sorted = [...set].sort((a, b) => a - b);
  const out = [];
  sorted.forEach((p, i) => { if (i && p - sorted[i - 1] > 1) out.push("…" + p); out.push(p); });
  return out;
});
// 3.17.0: "Go to page" -- any page by its number (shown when some pages are hidden behind "…")
const typed = ref("");
function jump() {
  const n = Math.round(Number(typed.value));
  if (!Number.isFinite(n) || typed.value === "") return;
  const to = Math.min(Math.max(n, 1), props.totalPages);
  typed.value = "";
  if (to !== props.page) emit("go", to);
}
</script>

<template>
  <nav v-if="totalPages > 1" class="pager" :aria-label="$t('Pages')">
    <button class="btn btn-sm btn-icon" :disabled="page <= 1" :aria-label="$t('Previous page')" @click="emit('go', page - 1)"><Icon name="left" /></button>
    <template v-for="p in pages" :key="p">
      <span v-if="typeof p === 'string'" class="gap">…</span>
      <button v-else class="btn btn-sm" :class="{ active: p === page }" :aria-current="p === page ? 'page' : null" @click="emit('go', p)">{{ p }}</button>
    </template>
    <button class="btn btn-sm btn-icon" :disabled="page >= totalPages" :aria-label="$t('Next page')" @click="emit('go', page + 1)"><Icon name="right" /></button>
    <form v-if="pages.some((p) => typeof p === 'string')" class="jump" @submit.prevent="jump">
      <input v-model="typed" class="input input-num" type="number" min="1" :max="totalPages" inputmode="numeric"
             :placeholder="$t('Page')" :aria-label="$t('Go to page (1–{n})', { n: totalPages })" :title="$t('Go to page (1–{n})', { n: totalPages })">
      <button class="btn btn-sm" type="submit" :disabled="typed === ''">{{ $t("Go") }}</button>
    </form>
  </nav>
</template>

<style scoped>
.pager { display: flex; align-items: center; justify-content: center; gap: 0.25rem; flex-wrap: wrap; }
.pager .btn { min-width: 2rem; }
.gap { color: var(--text-dim); padding: 0 0.25rem; }
.jump { display: flex; gap: 0.25rem; margin-left: 0.5rem; }
.jump input { width: 4.5rem; height: 2rem; }
</style>
