<script setup>
// 4.3.0: the setup wizard (installer phase 3) -- the settings that matter at the start, a step at a
// time: site keys and accounts; downloads and playback; performers, Radar and PMVStash; upkeep.
// Each step shows the same sections as Server Settings (they save the same way); Next offers to
// save what wasn't. Opens by itself once, after an admin signs in to a new library; Server
// Settings -> Setup wizard opens it any time. Where it got to is kept (backend
// routers/settings.py /api/setup-wizard).
import { t } from "../../lib/i18n.js";
import { ref, computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import ServerSettingsView from "./ServerSettingsView.vue";
import Icon from "../../components/Icon.vue";
import { api } from "../../lib/api.js";
import { toast } from "../../stores/toast.js";
import { askConfirm } from "../../stores/confirm.js";

const router = useRouter();
const STEPS = [
  { key: "welcome", title: t("Welcome") },
  { key: "keys", title: t("Site keys and accounts"), sections: [["credentials", t("Keys and accounts")]],
    intro: t("Your PMVHaven account or API key lets the app download; ThePornDB, FansDB, StashDB and PMVStash fill in performers and match videos; Gemini helps recognise songs; VirusTotal checks uploads. Each key has a Test button. All are optional — add them now or later.") },
  { key: "downloads", title: t("Downloads and playback"), sections: [["download", t("Downloads, folders and file names")], ["reencode", t("Re-encoding and converting while watching")]],
    intro: t("Where videos go and how they're named, and how videos are re-encoded or converted to a smaller size while you watch.") },
  { key: "people", title: t("Performers, Radar and PMVStash"), sections: [["performers", t("Performers")], ["pmvstash", "PMVStash"], ["radar", t("Radar")]],   // i18n-ignore: site name
    intro: t("How performer profiles are matched and shown, how videos are matched with PMVStash, and what the Radar looks for on PMVHaven (each user picks their own favourites and watch list on the Radar page).") },
  { key: "upkeep", title: t("Upkeep"), sections: [["work", t("Background work, CPU and memory")]],
    intro: t("How much of the computer background work may use, memory limits — and below, the places for backups, schedules, notifications and more users.") },
  { key: "done", title: t("Done") },
];
const index = ref(0);
const step = computed(() => STEPS[index.value]);
const parts = ref([]);           // the step's embedded settings sections
const busy = ref(false);
const setRef = (el, i) => { if (el) parts.value[i] = el; };

async function save(status, key) {
  try { await api("/api/setup-wizard", { method: "POST", body: { status, step: key } }); } catch { /* not worth stopping for */ }
}
onMounted(async () => {
  try {
    const s = await api("/api/setup-wizard");
    const at = s.state?.status === "open" ? STEPS.findIndex((x) => x.key === s.state.step) : -1;
    if (at > 0) index.value = at;
  } catch { /* starts at the beginning */ }
});

async function leaveStep() {
  const dirty = parts.value.filter((p) => p?.unsaved?.());
  if (!dirty.length) return true;
  const ok = await askConfirm(t("Some changes in this step aren't saved yet. Save them?"), { title: t("Not saved"), ok: t("Save"), cancel: t("Don't save") });
  if (ok) {
    busy.value = true;
    try { for (const p of dirty) await p.saveUnsaved(); } finally { busy.value = false; }
  }
  return true;
}
async function go(to) {
  if (to === index.value || busy.value) return;
  if (!(await leaveStep())) return;
  parts.value = [];
  index.value = Math.max(0, Math.min(STEPS.length - 1, to));
  window.scrollTo({ top: 0 });
  save("open", step.value.key);
}
async function finish() {
  if (!(await leaveStep())) return;
  await save("done", "done");
  toast(t("All set — change any of it later in Server Settings"), { type: "success" });
  router.push("/");
}
async function skip() {
  await save("skipped", step.value.key);
  toast(t("Setup wizard skipped — it's in Server Settings when you want it"), { type: "info" });
  router.push("/");
}
</script>

<template>
  <div class="page wizard">
    <header class="page-head">
      <div>
        <h1>{{ $t("Setup wizard") }}</h1>
        <p>{{ $t("The settings that matter at the start, a step at a time. Everything here is also in Server Settings.") }}</p>
      </div>
      <button v-if="step.key !== 'done'" class="btn btn-ghost btn-sm" @click="skip">{{ $t("Skip for now") }}</button>
    </header>

    <ol class="steps" :aria-label="$t('Steps')">
      <li v-for="(s, i) in STEPS" :key="s.key" :class="{ on: i === index, past: i < index }">
        <button type="button" :aria-current="i === index ? 'step' : undefined" @click="go(i)">
          <span class="n">{{ i < index ? "✓" : i + 1 }}</span><span class="t">{{ s.title }}</span></button>
      </li>
    </ol>

    <section v-if="step.key === 'welcome'" class="card panel intro">
      <h2>{{ $t("Let's set up PMV Nexus") }}</h2>
      <p>{{ $t("Four short steps: the sites' keys and your accounts, where videos go and how they play, performers with the Radar and PMVStash, and keeping things running. Nothing is required — every step can be skipped and changed later.") }}</p>
      <ul class="what">
        <li v-for="s in STEPS.slice(1, -1)" :key="s.key"><strong>{{ s.title }}</strong> — {{ s.intro }}</li>
      </ul>
    </section>

    <template v-else-if="step.key !== 'done'">
      <p class="muted lead">{{ step.intro }}</p>
      <div v-for="([tabKey, label], i) in step.sections" :key="step.key + tabKey" class="part">
        <h2 class="part-title">{{ label }}</h2>
        <ServerSettingsView :ref="(el) => setRef(el, i)" embedded :only="tabKey" />
      </div>
      <section v-if="step.key === 'upkeep'" class="card panel links">
        <h2>{{ $t("Also worth a look") }}</h2>
        <ul>
          <li><RouterLink :to="{ name: 'portal', params: { tab: 'backups' } }">{{ $t("Management → Backups") }}</RouterLink> — {{ $t("make a backup, and where they go; scheduled backups are a job in the Scheduler.") }}</li>
          <li><RouterLink :to="{ name: 'portal', params: { tab: 'scheduler' } }">{{ $t("Management → Scheduler") }}</RouterLink> — {{ $t("when the daily jobs run (Radar, matching, backups…), or switch them off.") }}</li>
          <li><RouterLink :to="{ name: 'portal', params: { tab: 'users' } }">{{ $t("Management → Users") }}</RouterLink> — {{ $t("accounts for other people, and what each may do.") }}</li>
          <li><RouterLink to="/settings">{{ $t("My Settings") }}</RouterLink> — {{ $t("your own notifications, look and player.") }}</li>
        </ul>
      </section>
    </template>

    <section v-else class="card panel intro">
      <h2>{{ $t("That's it") }}</h2>
      <p>{{ $t("Add videos with Add videos (a PMVHaven link) or Upload. Everything set here can be changed any time in Server Settings, and this wizard is there too.") }}</p>
    </section>

    <footer class="nav">
      <button class="btn" :disabled="index === 0 || busy" @click="go(index - 1)"><Icon name="left" :size="15" />{{ $t("Back") }}</button>
      <button v-if="step.key !== 'done'" class="btn btn-primary" :disabled="busy" @click="go(index + 1)">{{ index === 0 ? $t("Start") : $t("Next") }}<Icon name="right" :size="15" /></button>
      <button v-else class="btn btn-primary" :disabled="busy" @click="finish"><Icon name="check" :size="15" />{{ $t("Finish") }}</button>
    </footer>
  </div>
</template>

<style scoped>
.wizard { max-width: 64rem; }
.steps { list-style: none; margin: 1rem 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0.4rem; }
.steps button { display: inline-flex; align-items: center; gap: 0.45rem; border: 1px solid var(--border); background: var(--panel); color: var(--text-dim);
  border-radius: 999px; padding: 0.3rem 0.8rem 0.3rem 0.35rem; font: inherit; font-size: 0.84rem; cursor: pointer; }
.steps .n { display: inline-grid; place-items: center; width: 1.5rem; height: 1.5rem; border-radius: 50%; background: var(--panel-2); font-weight: 700; font-size: 0.78rem; }
.steps li.on button { border-color: var(--accent); color: var(--text); }
.steps li.on .n { background: var(--accent); color: var(--accent-contrast, #fff); }
.steps li.past .n { color: var(--success); }
.lead { margin: 0 0 0.75rem; }
.part { margin-bottom: 1.25rem; }
.part-title { font-size: 1.05rem; margin: 0 0 0.5rem; }
.intro p { margin: 0.25rem 0 0.75rem; }
.what { margin: 0; padding-left: 1.2rem; display: grid; gap: 0.45rem; font-size: 0.9rem; }
.links ul { margin: 0.5rem 0 0; padding-left: 1.2rem; display: grid; gap: 0.4rem; font-size: 0.9rem; }
.nav { position: sticky; bottom: 0; display: flex; justify-content: space-between; gap: 0.5rem; padding: 0.75rem 0;
  background: linear-gradient(transparent, var(--bg) 35%); margin-top: 1rem; }
.nav .btn { display: inline-flex; align-items: center; gap: 0.35rem; }
</style>
