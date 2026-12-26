<script setup>
// 4.3.0: what this user watches on the Radar (backend library_mixins/radar.py normalize_watch):
// their favourite performers (can be switched off), rules -- every part of a rule must match:
// a performer (favourite or not), tag, uploader or creator, or a combination -- and what never
// shows for them. Saved for this user only; the next look reads for it.
// 4.4.0: each rule is managed on its own -- a name, a colour (its chip on the Radar), on / off, its
// parts, duplicate / delete -- picked from the list on the left (stacked on a phone).
import { t } from "../../lib/i18n.js";
import { ref, computed, onMounted } from "vue";
import Icon from "../Icon.vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import { hasPermission } from "../../stores/session.js";
import { RULE_COLORS, ruleColor, colorName } from "../../lib/radarColors.js";

const emit = defineEmits(["close", "saved"]);
const FIELDS = { performer: t("Performer"), tag: t("Tag"), uploader: t("Uploader"), creator: t("Creator") };
const page = ref(null);
const error = ref("");
const w = ref({ favourites: true, rules: [], exclude: [] });
const saved = ref("");
const busy = ref(false);
const copy = (x) => JSON.parse(JSON.stringify(x));   // structuredClone can't copy Vue's reactive objects
const sel = ref("fav");                      // "fav" | "ex" | the index of a rule (number)
const partField = ref("performer");
const partValue = ref("");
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
const limits = computed(() => ({ rules: 100, parts: 6, exclude: 200, name: 60, ...(page.value?.limits || {}) }));
const colors = computed(() => page.value?.colors || Object.keys(RULE_COLORS));
const fold = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim().replace(/\s+/g, " ");
const same = (a, b) => a.field === b.field && fold(a.value) === fold(b.value);
const options = (field) => {
  const list = page.value?.suggest?.[field] || [];
  return field === "performer" ? [...new Set([...(page.value?.favourites || []), ...list])] : list;
};
const partText = (p) => (p.field === "performer" ? p.value : `${FIELDS[p.field]}: ${p.value}`);
// what the Radar shows for a rule without a name
const autoName = (r) => r.all.map(partText).join(" + ") || t("New rule");
const ruleName = (r) => r.name?.trim() || autoName(r);
const rule = computed(() => (typeof sel.value === "number" ? w.value.rules[sel.value] : null));
const ruleKey = (r) => r.all.map((p) => `${p.field}:${fold(p.value)}`).sort().join("|");
const duplicateOf = computed(() => {
  const r = rule.value;
  if (!r || !r.all.length) return null;
  return w.value.rules.find((o) => o !== r && o.all.length && ruleKey(o) === ruleKey(r)) || null;
});

function pick(s) { sel.value = s; partValue.value = ""; }
function newRule() {
  if (w.value.rules.length >= limits.value.rules) { toast(t("At most {n} rules", { n: limits.value.rules }), { type: "info" }); return; }
  const used = new Set(w.value.rules.map((r) => r.color || "amber"));
  const color = colors.value.find((c) => !used.has(c)) || "amber";
  w.value.rules.push({ id: "", name: "", color, on: true, all: [] });
  pick(w.value.rules.length - 1);
}
function duplicateRule() {
  const r = rule.value;
  if (!r) return;
  if (w.value.rules.length >= limits.value.rules) { toast(t("At most {n} rules", { n: limits.value.rules }), { type: "info" }); return; }
  w.value.rules.splice(sel.value + 1, 0, { ...copy(r), id: "", name: r.name ? t("{name} (copy)", { name: r.name }).slice(0, limits.value.name) : "" });
  pick(sel.value + 1);
}
function deleteRule() {
  if (!rule.value) return;
  w.value.rules.splice(sel.value, 1);
  pick(w.value.rules.length ? Math.min(sel.value, w.value.rules.length - 1) : "fav");
}
function moveRule(step) {
  const i = sel.value, j = i + step;
  if (!rule.value || j < 0 || j >= w.value.rules.length) return;
  const [r] = w.value.rules.splice(i, 1);
  w.value.rules.splice(j, 0, r);
  sel.value = j;
}
function addPart() {
  const r = rule.value;
  const value = partValue.value.trim();
  if (!r || !value) return;
  const part = { field: partField.value, value };
  if (r.all.some((p) => same(p, part))) { partValue.value = ""; return; }
  if (r.all.length >= limits.value.parts) { toast(t("A rule has at most {n} parts", { n: limits.value.parts }), { type: "info" }); return; }
  r.all.push(part);
  partValue.value = "";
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

// rules without any part aren't saved (the server drops them too): say so first
const empty = computed(() => w.value.rules.filter((r) => !r.all.length).length);
async function save(lookNow = false) {
  if (empty.value) {
    const first = w.value.rules.findIndex((r) => !r.all.length);
    pick(first);
    toast(t("Give the rule at least one part, or delete it"), { type: "info" });
    return;
  }
  busy.value = true;
  try {
    const r = await api("/api/radar/watch", { method: "PUT", body: w.value });
    w.value = copy(r.watch);
    saved.value = JSON.stringify(w.value);
    if (typeof sel.value === "number" && sel.value >= w.value.rules.length) pick(w.value.rules.length ? w.value.rules.length - 1 : "fav");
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
    <div v-else class="rw-body">
      <!-- the list: favourites, each rule, what never shows -->
      <nav class="rw-nav" :aria-label="$t('What I watch')">
        <button class="rw-item" :class="{ on: sel === 'fav' }" @click="pick('fav')">
          <span class="rw-dot fav">♥</span><span class="rw-name">{{ $t("My favourite performers") }}</span>
          <span class="rw-n">{{ w.favourites ? page.favourites.length : $t("off") }}</span></button>
        <div class="rw-group">{{ $t("Rules") }} <span class="rw-n">{{ w.rules.length }}</span></div>
        <button v-for="(r, i) in w.rules" :key="r.id || `new${i}`" class="rw-item" :class="{ on: sel === i, off: !r.on }" @click="pick(i)">
          <span class="rw-dot" :style="{ background: ruleColor(r.color) }" /><span class="rw-name" dir="auto">{{ ruleName(r) }}</span>
          <span v-if="!r.on" class="rw-n">{{ $t("off") }}</span>
          <span v-else-if="!r.all.length" class="rw-n warn">{{ $t("empty") }}</span></button>
        <button class="rw-item add" @click="newRule"><Icon name="plus" :size="14" />{{ $t("New rule") }}</button>
        <div class="rw-group" />
        <button class="rw-item" :class="{ on: sel === 'ex' }" @click="pick('ex')">
          <span class="rw-dot ex">⊘</span><span class="rw-name">{{ $t("Never show") }}</span><span class="rw-n">{{ w.exclude.length }}</span></button>
      </nav>

      <div class="rw-pane">
        <!-- favourites -->
        <template v-if="sel === 'fav'">
          <h3>{{ $t("My favourite performers") }}</h3>
          <label class="rw-switch"><input v-model="w.favourites" type="checkbox">
            <span>{{ $t("Look for my favourite performers' new videos") }}</span></label>
          <p class="rw-hint">{{ $tn("You have {n} favourite performer.", "You have {n} favourite performers.", page.favourites.length) }}
            <router-link to="/performers" class="rw-link">{{ $t("Pick favourites") }}</router-link></p>
          <p class="rw-hint">{{ $t("Switch this off to see only what your rules find.") }}</p>
        </template>

        <!-- one rule -->
        <template v-else-if="rule">
          <div class="rw-title">
            <span class="rw-dot big" :style="{ background: ruleColor(rule.color) }" />
            <input v-model="rule.name" class="rw-input name" :maxlength="limits.name" :placeholder="autoName(rule)" :aria-label="$t('Rule name')" dir="auto">
          </div>
          <p class="rw-hint">{{ $t("The name shows on its chip on the Radar and in notifications. Empty: its parts are shown.") }}</p>
          <div class="rw-colors" role="radiogroup" :aria-label="$t('Colour')">
            <button v-for="c in colors" :key="c" type="button" role="radio" class="rw-swatch" :class="{ on: (rule.color || 'amber') === c }"
                    :aria-checked="(rule.color || 'amber') === c" :title="colorName(c)" :aria-label="colorName(c)"
                    :style="{ background: ruleColor(c) }" @click="rule.color = c === 'amber' ? '' : c" />
          </div>
          <label class="rw-switch"><input v-model="rule.on" type="checkbox"><span>{{ $t("On — this rule looks for videos") }}</span></label>

          <h4>{{ $t("Parts") }}</h4>
          <p class="rw-hint">{{ $t("A video shows up when it matches every part of the rule. One part watches a performer (favourite or not), a tag, an uploader or a creator; more parts make a combination, like a performer with a tag. Rules that share some parts are separate rules.") }}</p>
          <ul v-if="rule.all.length" class="rw-parts">
            <li v-for="(p, k) in rule.all" :key="k">
              <span v-if="k" class="rw-plus">+</span>
              <span class="rw-chip" :class="p.field" dir="auto">{{ partText(p) }}</span>
              <button class="rw-del" :aria-label="$t('Remove')" :title="$t('Remove')" @click="rule.all.splice(k, 1)"><Icon name="x" :size="14" /></button>
            </li>
          </ul>
          <p v-else class="rw-hint dim">{{ $t("No parts yet — add one below.") }}</p>
          <form class="rw-row" @submit.prevent="addPart">
            <select v-model="partField" class="rw-select" :aria-label="$t('Kind')">
              <option v-for="(label, key) in FIELDS" :key="key" :value="key">{{ label }}</option>
            </select>
            <input v-model="partValue" class="rw-input" :list="`rw-${partField}`" maxlength="100" :placeholder="$t('Name…')" :aria-label="$t('Name')">
            <button type="submit" class="rbtn ghost" :disabled="!partValue.trim()">{{ rule.all.length ? $t("And…") : $t("Add") }}</button>
          </form>
          <p v-if="duplicateOf" class="rw-hint warn">{{ $t("“{name}” has exactly these parts already; only one of them is kept.", { name: ruleName(duplicateOf) }) }}</p>

          <div class="rw-acts">
            <button class="rbtn ghost" :disabled="sel === 0" :title="$t('Move up')" :aria-label="$t('Move up')" @click="moveRule(-1)"><Icon name="arrow-up" :size="15" /></button>
            <button class="rbtn ghost" :disabled="sel === w.rules.length - 1" :title="$t('Move down')" :aria-label="$t('Move down')" @click="moveRule(1)"><Icon name="arrow-down" :size="15" /></button>
            <button class="rbtn ghost" @click="duplicateRule"><Icon name="copy" :size="15" />{{ $t("Duplicate") }}</button>
            <button class="rbtn ghost danger" @click="deleteRule"><Icon name="trash" :size="15" />{{ $t("Delete rule") }}</button>
          </div>
        </template>

        <!-- never show -->
        <template v-else-if="sel === 'ex'">
          <h3>{{ $t("Never show") }}</h3>
          <p class="rw-hint">{{ $t("Videos with any of these never show for you, even with a favourite in them.") }}</p>
          <ul v-if="w.exclude.length" class="rw-list chips">
            <li v-for="(p, i) in w.exclude" :key="i">
              <span class="rw-chip ex" :class="p.field" dir="auto">{{ FIELDS[p.field] }}: {{ p.value }}</span>
              <button class="rw-del" :aria-label="$t('Remove')" :title="$t('Remove')" @click="w.exclude.splice(i, 1)"><Icon name="x" :size="14" /></button>
            </li>
          </ul>
          <p v-else class="rw-hint dim">{{ $t("Nothing yet.") }}</p>
          <form class="rw-row" @submit.prevent="addExclude">
            <select v-model="exField" class="rw-select" :aria-label="$t('Kind')">
              <option v-for="(label, key) in FIELDS" :key="key" :value="key">{{ label }}</option>
            </select>
            <input v-model="exValue" class="rw-input" :list="`rw-${exField}`" maxlength="100" :placeholder="$t('Name…')" :aria-label="$t('Name')">
            <button type="submit" class="rbtn ghost" :disabled="!exValue.trim()">{{ $t("Add") }}</button>
          </form>
        </template>
      </div>

      <datalist v-for="(label, key) in FIELDS" :id="`rw-${key}`" :key="key">
        <option v-for="o in options(key)" :key="o" :value="o" />
      </datalist>
    </div>

    <footer v-if="page" class="rw-foot">
      <span v-if="dirty" class="rw-hint">{{ $t("Not saved yet") }}</span>
      <button class="rbtn ghost" @click="emit('close')">{{ dirty ? $t("Cancel") : $t("Close") }}</button>
      <button v-if="hasPermission('settings.manage')" class="rbtn ghost" :disabled="busy || !dirty" @click="save(true)">{{ $t("Save and look now") }}</button>
      <button class="rbtn" :disabled="busy || !dirty" @click="save(false)">{{ $t("Save") }}</button>
    </footer>
  </section>
</template>

<style scoped>
.rwatch { padding: 1rem 1.1rem; margin-bottom: 1rem; border: 1px solid var(--r-line); border-radius: 1rem; background: color-mix(in srgb, var(--r-panel) 92%, transparent); color: var(--r-text); }
.rw-head { display: flex; align-items: center; justify-content: space-between; }
.rw-head h2 { margin: 0; font-size: 1.15rem; }
.rw-body { display: grid; grid-template-columns: minmax(13rem, 17rem) 1fr; gap: 1rem; margin-top: 0.75rem; }
@media (max-width: 720px) { .rw-body { grid-template-columns: 1fr; } }
.rw-nav { display: flex; flex-direction: column; gap: 0.15rem; border-inline-end: 1px solid var(--r-line); padding-inline-end: 0.75rem; max-height: 28rem; overflow-y: auto; }
@media (max-width: 720px) { .rw-nav { border-inline-end: 0; padding-inline-end: 0; border-bottom: 1px solid var(--r-line); padding-bottom: 0.5rem; max-height: 14rem; } }
.rw-group { margin: 0.6rem 0 0.2rem; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--r-text-dim); }
.rw-item { display: flex; align-items: center; gap: 0.5rem; width: 100%; text-align: start; border: 1px solid transparent; background: none; color: var(--r-text); border-radius: 0.6rem; padding: 0.4rem 0.55rem; font: inherit; font-size: 0.875rem; cursor: pointer; }
.rw-item:hover { background: color-mix(in srgb, var(--r-card) 70%, transparent); }
.rw-item.on { border-color: var(--r-accent); background: color-mix(in srgb, var(--r-accent) 14%, transparent); }
.rw-item.off .rw-name { opacity: 0.55; text-decoration: line-through; }
.rw-item.add { color: var(--r-accent); }
.rw-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rw-dot { width: 0.75rem; height: 0.75rem; border-radius: 50%; flex: none; display: inline-flex; align-items: center; justify-content: center; font-size: 0.7rem; }
.rw-dot.fav { color: var(--r-accent); width: auto; height: auto; }
.rw-dot.ex { color: var(--r-text-dim); width: auto; height: auto; }
.rw-dot.big { width: 1.1rem; height: 1.1rem; }
.rw-n { color: var(--r-text-dim); font-size: 0.75rem; }
.rw-n.warn, .rw-hint.warn { color: #fbbf24; }
.rw-pane { min-width: 0; }
.rw-pane h3 { margin: 0 0 0.4rem; font-size: 1rem; }
.rw-pane h4 { margin: 1rem 0 0.2rem; font-size: 0.9rem; }
.rw-title { display: flex; align-items: center; gap: 0.6rem; }
.rw-colors { display: flex; flex-wrap: wrap; gap: 0.4rem; margin: 0.25rem 0 0.6rem; }
.rw-swatch { width: 1.6rem; height: 1.6rem; border-radius: 50%; border: 2px solid transparent; cursor: pointer; box-shadow: inset 0 0 0 2px rgba(0, 0, 0, 0.25); }
.rw-swatch.on { border-color: var(--r-text); }
.rw-x, .rw-del { border: 0; background: none; color: var(--r-text-dim); cursor: pointer; padding: 0.25rem; border-radius: 0.4rem; display: inline-flex; }
.rw-x:hover, .rw-del:hover { color: var(--r-accent); }
.rw-hint { margin: 0.2rem 0 0.5rem; color: var(--r-text-dim); font-size: 0.8125rem; }
.rw-hint.dim { font-style: italic; }
.rw-error { color: #fca5a5; }
.rw-switch { display: flex; align-items: center; gap: 0.5rem; margin: 0.5rem 0; font-size: 0.9rem; }
.rw-link { color: var(--r-accent); margin-inline-start: 0.35rem; }
.rw-list { list-style: none; margin: 0 0 0.5rem; padding: 0; display: grid; gap: 0.35rem; }
.rw-list.chips { display: flex; flex-wrap: wrap; gap: 0.35rem 0.6rem; }
.rw-list li, .rw-parts li { display: flex; align-items: center; gap: 0.3rem; }
.rw-parts { list-style: none; margin: 0 0 0.5rem; padding: 0; display: flex; flex-wrap: wrap; gap: 0.35rem; }
.rw-plus { color: var(--r-text-dim); font-weight: 700; }
.rw-chip { border: 1px solid var(--r-line); border-radius: 999px; padding: 0.2rem 0.65rem; font-size: 0.8125rem; background: color-mix(in srgb, var(--r-card) 85%, transparent); color: var(--r-text); font-family: inherit; }
.rw-chip.performer { border-color: color-mix(in srgb, var(--r-accent) 60%, transparent); }
.rw-chip.ex { border-style: dashed; }
.rw-row { display: flex; flex-wrap: wrap; align-items: center; gap: 0.45rem; }
.rw-select, .rw-input { background: var(--r-bg); color: var(--r-text); border: 1px solid var(--r-line); border-radius: 0.6rem; padding: 0.35rem 0.6rem; font: inherit; font-size: 0.875rem; }
.rw-input { flex: 1 1 12rem; min-width: 0; }
.rw-input.name { font-size: 1rem; font-weight: 600; }
.rw-acts { display: flex; flex-wrap: wrap; gap: 0.4rem; margin-top: 1rem; }
.rbtn.danger:hover { border-color: #f87171; color: #f87171; }
.rw-foot { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 0.5rem; margin-top: 1rem; padding-top: 0.75rem; border-top: 1px solid var(--r-line); }
.rw-foot .rw-hint { margin: 0 auto 0 0; }
</style>
