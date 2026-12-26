<script setup>
// 4.3.0: what this user watches on the Radar (backend library_mixins/radar.py normalize_watch):
// their favourite performers (can be switched off), rules -- every part of a rule must match:
// a performer (favourite or not), tag, uploader or creator, or a combination -- and what never
// shows for them. Saved for this user only; the next look reads for it.
import { t } from "../../lib/i18n.js";
import { ref, computed, onMounted } from "vue";
import Icon from "../Icon.vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import { hasPermission } from "../../stores/session.js";

const emit = defineEmits(["close", "saved"]);
const FIELDS = { performer: t("Performer"), tag: t("Tag"), uploader: t("Uploader"), creator: t("Creator") };
const page = ref(null);
const error = ref("");
const w = ref({ favourites: true, rules: [], exclude: [] });
const saved = ref("");
const busy = ref(false);
const copy = (x) => JSON.parse(JSON.stringify(x));   // structuredClone can't copy Vue's reactive objects
const draft = ref([]);                       // the rule being built: [{field, value}]
const ruleField = ref("performer");
const ruleValue = ref("");
const exField = ref("tag");
const exValue = ref("");

onMounted(async () => {
  try {
    page.value = await api("/api/radar/watch");
    w.value = copy(page.value.watch);
    saved.value = JSON.stringify(w.value);
  } catch (err) { error.value = err.message || t("Could not load what you watch"); }
});
const dirty = computed(() => page.value && JSON.stringify(w.value) !== saved.value);
const limits = computed(() => page.value?.limits || { rules: 100, parts: 6, exclude: 200 });
const fold = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim().replace(/\s+/g, " ");
const same = (a, b) => a.field === b.field && fold(a.value) === fold(b.value);
const options = (field) => {
  const list = page.value?.suggest?.[field] || [];
  return field === "performer" ? [...new Set([...(page.value?.favourites || []), ...list])] : list;
};
const partText = (p) => (p.field === "performer" ? p.value : `${FIELDS[p.field]}: ${p.value}`);

function addPart() {
  const value = ruleValue.value.trim();
  if (!value) return;
  const part = { field: ruleField.value, value };
  if (draft.value.some((p) => same(p, part))) { ruleValue.value = ""; return; }
  if (draft.value.length >= limits.value.parts) { toast(t("A rule has at most {n} parts", { n: limits.value.parts }), { type: "info" }); return; }
  draft.value.push(part);
  ruleValue.value = "";
}
function addRule() {
  if (ruleValue.value.trim()) addPart();
  if (!draft.value.length) return;
  const key = (r) => r.map((p) => `${p.field}:${fold(p.value)}`).sort().join("|");
  if (w.value.rules.some((r) => key(r.all) === key(draft.value))) {
    toast(t("That rule is in your list already"), { type: "info" });
  } else if (w.value.rules.length >= limits.value.rules) {
    toast(t("At most {n} rules", { n: limits.value.rules }), { type: "info" });
  } else {
    w.value.rules.push({ id: "", all: draft.value });
  }
  draft.value = [];
}
function addExclude() {
  const value = exValue.value.trim();
  if (!value) return;
  const part = { field: exField.value, value };
  if (!w.value.exclude.some((p) => same(p, part))) {
    if (w.value.exclude.length >= limits.value.exclude) { toast(t("At most {n} exclusions", { n: limits.value.exclude }), { type: "info" }); return; }
    w.value.exclude.push(part);
  }
  exValue.value = "";
}

async function save(lookNow = false) {
  busy.value = true;
  try {
    const r = await api("/api/radar/watch", { method: "PUT", body: w.value });
    w.value = copy(r.watch);
    saved.value = JSON.stringify(w.value);
    if (lookNow) {
      await api("/api/radar/run", { method: "POST" });
      toast(t("Saved — looking for new videos now (see Tasks)"), { type: "success" });
    } else {
      toast(t("Saved — the next look finds what you added"), { type: "success" });
    }
    emit("saved");
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = false; }
}
</script>

<template>
  <section class="rwatch" :aria-label="$t('What I watch')">
    <header class="rw-head">
      <h2>{{ $t("What I watch") }}</h2>
      <button class="rw-x" :aria-label="$t('Close')" @click="emit('close')"><Icon name="x" :size="16" /></button>
    </header>
    <p v-if="error" class="rw-error">{{ error }}</p>
    <p v-else-if="!page" class="rw-hint">{{ $t("Loading…") }}</p>
    <template v-else>
      <label class="rw-switch">
        <input v-model="w.favourites" type="checkbox">
        <span>{{ $t("My favourite performers") }} <span class="rw-n">{{ page.favourites.length }}</span></span>
        <router-link to="/performers" class="rw-link">{{ $t("Pick favourites") }}</router-link>
      </label>

      <h3>{{ $t("Also watch") }}</h3>
      <p class="rw-hint">{{ $t("A video shows up when it matches every part of a rule. One part watches a performer (favourite or not), a tag, an uploader or a creator; more parts make a combination, like a performer with a tag.") }}</p>
      <ul v-if="w.rules.length" class="rw-list">
        <li v-for="(r, i) in w.rules" :key="r.id || i">
          <span class="rw-rule"><template v-for="(p, k) in r.all" :key="k"><span v-if="k" class="rw-plus">+</span><span class="rw-chip" :class="p.field" dir="auto">{{ partText(p) }}</span></template></span>
          <button class="rw-del" :aria-label="$t('Remove')" :title="$t('Remove')" @click="w.rules.splice(i, 1)"><Icon name="trash" :size="14" /></button>
        </li>
      </ul>
      <p v-else class="rw-hint dim">{{ $t("Nothing yet.") }}</p>
      <form class="rw-build" @submit.prevent="addRule">
        <div v-if="draft.length" class="rw-rule draft">
          <template v-for="(p, k) in draft" :key="k"><span v-if="k" class="rw-plus">+</span>
            <button type="button" class="rw-chip" :class="p.field" :title="$t('Remove')" dir="auto" @click="draft.splice(k, 1)">{{ partText(p) }} ×</button></template>
        </div>
        <div class="rw-row">
          <select v-model="ruleField" class="rw-select" :aria-label="$t('Kind')">
            <option v-for="(label, key) in FIELDS" :key="key" :value="key">{{ label }}</option>
          </select>
          <input v-model="ruleValue" class="rw-input" :list="`rw-${ruleField}`" maxlength="100" :placeholder="$t('Name…')" :aria-label="$t('Name')">
          <button type="button" class="rbtn ghost" :disabled="!ruleValue.trim()" @click="addPart">{{ $t("And…") }}</button>
          <button type="submit" class="rbtn" :disabled="!ruleValue.trim() && !draft.length">{{ $t("Add rule") }}</button>
        </div>
      </form>

      <h3>{{ $t("Never show") }}</h3>
      <p class="rw-hint">{{ $t("Videos with any of these never show for you, even with a favourite in them.") }}</p>
      <ul v-if="w.exclude.length" class="rw-list chips">
        <li v-for="(p, i) in w.exclude" :key="i">
          <span class="rw-chip ex" :class="p.field" dir="auto">{{ FIELDS[p.field] }}: {{ p.value }}</span>
          <button class="rw-del" :aria-label="$t('Remove')" :title="$t('Remove')" @click="w.exclude.splice(i, 1)"><Icon name="x" :size="14" /></button>
        </li>
      </ul>
      <form class="rw-row" @submit.prevent="addExclude">
        <select v-model="exField" class="rw-select" :aria-label="$t('Kind')">
          <option v-for="(label, key) in FIELDS" :key="key" :value="key">{{ label }}</option>
        </select>
        <input v-model="exValue" class="rw-input" :list="`rw-${exField}`" maxlength="100" :placeholder="$t('Name…')" :aria-label="$t('Name')">
        <button type="submit" class="rbtn ghost" :disabled="!exValue.trim()">{{ $t("Add") }}</button>
      </form>

      <datalist v-for="(label, key) in FIELDS" :id="`rw-${key}`" :key="key">
        <option v-for="o in options(key)" :key="o" :value="o" />
      </datalist>

      <footer class="rw-foot">
        <span v-if="dirty" class="rw-hint">{{ $t("Not saved yet") }}</span>
        <button class="rbtn ghost" @click="emit('close')">{{ dirty ? $t("Cancel") : $t("Close") }}</button>
        <button v-if="hasPermission('settings.manage')" class="rbtn ghost" :disabled="busy || !dirty" @click="save(true)">{{ $t("Save and look now") }}</button>
        <button class="rbtn" :disabled="busy || !dirty" @click="save(false)">{{ $t("Save") }}</button>
      </footer>
    </template>
  </section>
</template>

<style scoped>
.rwatch { padding: 1rem 1.1rem; margin-bottom: 1rem; border: 1px solid var(--r-line); border-radius: 1rem; background: color-mix(in srgb, var(--r-panel) 92%, transparent); color: var(--r-text); }
.rw-head { display: flex; align-items: center; justify-content: space-between; }
.rw-head h2 { margin: 0; font-size: 1.15rem; }
.rwatch h3 { margin: 1rem 0 0.25rem; font-size: 0.95rem; }
.rw-x, .rw-del { border: 0; background: none; color: var(--r-text-dim); cursor: pointer; padding: 0.25rem; border-radius: 0.4rem; display: inline-flex; }
.rw-x:hover, .rw-del:hover { color: var(--r-accent); }
.rw-hint { margin: 0.2rem 0 0.5rem; color: var(--r-text-dim); font-size: 0.8125rem; }
.rw-hint.dim { font-style: italic; }
.rw-error { color: #fca5a5; }
.rw-switch { display: flex; align-items: center; gap: 0.5rem; margin-top: 0.75rem; font-size: 0.9rem; }
.rw-n { color: var(--r-text-dim); font-size: 0.8rem; }
.rw-link { color: var(--r-accent); font-size: 0.8125rem; margin-inline-start: auto; }
.rw-list { list-style: none; margin: 0 0 0.5rem; padding: 0; display: grid; gap: 0.35rem; }
.rw-list.chips { display: flex; flex-wrap: wrap; gap: 0.35rem 0.6rem; }
.rw-list li { display: flex; align-items: center; gap: 0.4rem; }
.rw-rule { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 0.3rem; }
.rw-rule.draft { margin-bottom: 0.4rem; }
.rw-plus { color: var(--r-text-dim); font-weight: 700; }
.rw-chip { border: 1px solid var(--r-line); border-radius: 999px; padding: 0.2rem 0.65rem; font-size: 0.8125rem; background: color-mix(in srgb, var(--r-card) 85%, transparent); color: var(--r-text); font-family: inherit; }
button.rw-chip { cursor: pointer; }
.rw-chip.performer { border-color: color-mix(in srgb, var(--r-accent) 60%, transparent); }
.rw-chip.ex { border-style: dashed; }
.rw-row { display: flex; flex-wrap: wrap; align-items: center; gap: 0.45rem; }
.rw-select, .rw-input { background: var(--r-bg); color: var(--r-text); border: 1px solid var(--r-line); border-radius: 0.6rem; padding: 0.35rem 0.6rem; font: inherit; font-size: 0.875rem; }
.rw-input { flex: 1 1 12rem; min-width: 0; }
.rw-foot { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 0.5rem; margin-top: 1rem; padding-top: 0.75rem; border-top: 1px solid var(--r-line); }
.rw-foot .rw-hint { margin: 0 auto 0 0; }
</style>
