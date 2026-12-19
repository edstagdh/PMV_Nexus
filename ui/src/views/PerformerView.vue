<script setup>
// A performer's profile (/performer/<any of their names>): photo, details and
// bio from ThePornDB, the names they have in the library (aliases), their videos
// and similar performers you have. For the admin: split a wrongly merged name off; 3.17.0: the
// profiles on ThePornDB, FansDB and StashDB, the same way for all three (SitesPanel).
import { t } from "../lib/i18n.js";
import { askConfirm } from "../stores/confirm.js";
import { ref, computed, watch, onBeforeUnmount } from "vue";
import { useRouter } from "vue-router";
import Icon from "../components/Icon.vue";
import VideoCard from "../components/VideoCard.vue";
import PhotoSlideshow from "../components/PhotoSlideshow.vue";
import PerformerPhotos from "../components/PerformerPhotos.vue";
import PhotoChooser from "../components/PhotoChooser.vue";
import PerformerDetailsForm from "../components/PerformerDetailsForm.vue";
import SitesPanel from "../components/SitesPanel.vue";
import BabepediaPanel from "../components/BabepediaPanel.vue";
import FaceVideos from "../components/faces/FaceVideos.vue";
import PerformerPlaceholder from "../components/PerformerPlaceholder.vue";
import PerformerMerge from "../components/PerformerMerge.vue";
import { api, qs } from "../lib/api.js";
import { hasPermission } from "../stores/session.js";
import { onLibraryChange } from "../stores/live.js";
import { setPageTitle } from "../lib/title.js";
import { toast } from "../stores/toast.js";
import { isFavorite, setFavorite, loadBadges } from "../stores/performerBadges.js";

const props = defineProps({ name: String });
const router = useRouter();
const prof = ref(null);
const videos = ref(null);
const error = ref("");
const busy = ref("");
const showBio = ref(false);
const choosing = ref(false); // 3.15.0 "Choose photos" (PhotoChooser)
const showPhotos = ref(false); // t("Your photos") panel (2.16.0); always shown once there are some
const canManage = computed(() => hasPermission("performers.manage"));

async function load() {
  try {
    prof.value = await api(`/api/performers/profile?${qs({ name: props.name })}`);
    error.value = "";
    const names = prof.value.names.map((n) => n.name);
    const r = await api(`/api/library?${qs({ statuses: "done", performers: names.length ? names : [props.name], page_size: 60, sort_key: "download_datetime", sort_dir: "desc" })}`);
    videos.value = r;
  } catch (err) { error.value = err.message || t("Could not load this performer"); }
}
watch(() => props.name, () => { prof.value = null; videos.value = null; load(); }, { immediate: true });
watch(prof, (p) => setPageTitle(`/performer/${props.name}`, p?.name || props.name));
const stop = onLibraryChange((changed) => { if (!changed || changed.some((c) => c === "performers" || c.startsWith("performer:"))) load(); });
onBeforeUnmount(stop);

const p = computed(() => prof.value?.performer);
// Whose photos: the ThePornDB profile, or -- not on ThePornDB (2.17.0) -- the
// name's own (photos added by hand, placeholder gender).
const owner = computed(() => p.value || prof.value?.local || null);
// 3.9.0: a performer not on ThePornDB can have details typed in (PerformerDetailsForm)
const local = computed(() => (!p.value && prof.value?.local) || null);
const editingDetails = ref(false);
const shownAliases = computed(() => p.value?.aliases || local.value?.aliases || []);
const shownBio = computed(() => p.value?.bio || local.value?.bio || "");
const localLinks = computed(() => local.value?.links || p.value?.more_links || []);
const findingBp = ref(false); // the Babepedia panel (3.15.0)
const merging = ref(false);   // 3.17.8: "Merge into…" (PerformerMerge)
const canNames = hasPermission("names.manage");
watch(() => props.name, () => { findingBp.value = false; merging.value = false; });
function merged(into) { merging.value = false; router.replace({ name: "performer", params: { name: into } }); }
// 3.17.0: matched = a profile on any of ThePornDB / FansDB / StashDB (not everyone is on every site,
// and not every install has every site's key); the sites in the order set in Server Settings
const linkedSites = computed(() => (prof.value?.sites || []).filter((s) => s.status === "linked"));
const matchedTo = computed(() => linkedSites.value.map((s) => s.label));
const anySiteKey = computed(() => (prof.value?.sites || []).some((x) => x.configured));
async function setGender(gender) {
  busy.value = "gender";
  try { await api("/api/performers/gender", { method: "POST", body: { name: props.name, gender } }); await load(); loadBadges(true); }
  catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { busy.value = ""; }
}
const LABELS = {
  gender: t("Gender"), birthday: t("Born"), deathday: t("Died"), birthplace: t("Birthplace"), nationality: t("Nationality"),
  ethnicity: t("Ethnicity"), astrology: t("Star sign"), height: t("Height"), weight: t("Weight"), measurements: t("Measurements"),
  cupsize: t("Cup size"), fake_boobs: t("Enhanced"), hair_colour: t("Hair"), eye_colour: t("Eyes"), tattoos: t("Tattoos"),
  piercings: t("Piercings"),
};
const facts = computed(() => {
  const src = p.value || local.value;
  const e = src?.extras || {};
  const out = [];
  if (src?.age != null) out.push([t("Age"), e.deathday ? t("{age} (at death)", { age: src.age }) : String(src.age)]);
  for (const [k, label] of Object.entries(LABELS)) {
    const v = e[k];
    if (v === null || v === undefined || v === "") continue;
    out.push([label, typeof v === "boolean" ? (v ? t("Yes") : t("No")) : v]);
  }
  if (e.career_start_year) out.push([t("Active"), e.career_end_year ? `${e.career_start_year}–${e.career_end_year}` : t("{from} – now", { from: e.career_start_year })]);
  return out;
});
const otherNames = computed(() => (prof.value?.names || []).filter((n) => !n.main));
// 3.5.0: favourite performer -- all their names in the library count.
const allNames = computed(() => [...new Set([props.name, prof.value?.name, ...(prof.value?.names || []).map((n) => n.name)].filter(Boolean))]);
const favorite = computed(() => allNames.value.some((n) => isFavorite(n)));

// 4.1.0: look for them on PMVHaven now (the Radar's days) -- the found videos go onto the Radar
const canRadar = hasPermission("radar.view");
const radarBusy = ref(false);
async function lookOnRadar() {
  radarBusy.value = true;
  const name = allNames.value.find((n) => isFavorite(n)) || prof.value.name;
  try {
    const r = await api("/api/radar/performer", { method: "POST", body: { name } });
    toast(r.videos ? t("{n} of their videos on the Radar ({new} new)", { n: r.videos, new: r.new }) : t("Nothing of theirs on PMVHaven in the Radar's days"),
      { type: r.videos ? "success" : "info", link: r.videos ? "/radar" : null });
  } catch (err) { toast(err.message || t("That didn't work"), { type: "error" }); }
  finally { radarBusy.value = false; }
}
const longBio = computed(() => shownBio.value.length > 420);

function inLibrary() { router.push({ name: "library", query: { performer: prof.value.names.map((n) => n.name) } }); }
async function split(n) {
  if (!(await askConfirm(t("“{name}” isn't {performer}? It stops being shown as {performer}, won't be merged into that profile again, and is looked up on its own.", { name: n.name, performer: p.value.name }), { ok: t("Someone else") }))) return;
  busy.value = n.name;
  try { await api("/api/performers/split", { method: "POST", body: { name: n.name } }); toast(t("“{name}” split off", { name: n.name })); await load(); }
  catch (err) { toast(err.message || t("Could not split"), { type: "error" }); }
  finally { busy.value = ""; }
}
</script>

<template>
  <div class="page perf">
    <p v-if="error" class="empty"><span class="empty-icon">👤</span>{{ error }}</p>
    <div v-else-if="!prof" class="skeleton" style="height: 18rem; border-radius: var(--radius-lg)" />
    <template v-else>
      <header class="head card">
        <PhotoSlideshow :photos="owner?.photos?.length ? owner.photos : owner?.photo ? [owner.photo] : []" :alt="prof.name" :sources="owner?.photo_sources || []"
                        :gender="owner?.gender || 'unknown'" />
        <div class="head-text">
          <h1>{{ prof.name }}<span v-if="p?.disambiguation" class="muted dis"> ({{ p.disambiguation }})</span></h1>
          <p v-if="shownAliases.length" class="muted small">{{ $t("Also known as {names}", { names: shownAliases.join(", ") }) }}</p>
          <p v-if="matchedTo.length || prof.status !== 'unknown'" class="small match" :class="matchedTo.length ? 'ok-text' : 'muted'">
            <template v-if="matchedTo.length">✓ {{ $t("Matched: {sites}", { sites: matchedTo.join(" · ") }) }}</template>
            <template v-else-if="prof.status !== 'unknown'">{{ $t("Not matched to a profile yet (ThePornDB, StashDB, FansDB or PMVStash).") }}</template></p>
          <p v-if="!anySiteKey && !matchedTo.length && prof.status !== 'unknown'" class="muted">{{ $t("Add a ThePornDB, StashDB, FansDB or PMVStash API key in Server Settings → Credentials to match performers to profiles.") }}</p>
          <p v-if="prof.status === 'unknown'" class="muted">{{ $t("No videos with this performer.") }}</p>
          <dl v-if="facts.length" class="facts">
            <div v-for="[k, v] in facts" :key="k" class="fact"><dt>{{ k }}</dt><dd>{{ v }}</dd></div>
          </dl>
          <div class="actions">
            <button class="btn btn-sm btn-primary" @click="inLibrary"><Icon name="library" :size="15" />{{ $t("Videos in the library") }}</button>
            <button class="btn btn-sm fav-btn" :class="{ on: favorite }" :aria-pressed="favorite"
                    :title="favorite ? $t('Remove from your favourite performers') : $t('Add to your favourite performers (♥ on their badges; Library → sort Favourite performers)')"
                    @click="setFavorite(allNames, !favorite, prof.name)"><Icon name="heart" :size="14" />{{ favorite ? $t("Favourite") : $t("Add to favourites") }}</button>
            <button v-if="favorite && canRadar" class="btn btn-sm" :disabled="radarBusy" :title="$t('PMVHaven\'s videos of them from the Radar\'s days, onto your Radar')"
                    @click="lookOnRadar"><Icon name="radar" :size="14" />{{ radarBusy ? $t("Looking…") : $t("Look on the Radar") }}</button>
            <RouterLink :to="{ name: 'wall', query: { p: prof.name } }" class="btn btn-sm" :title="$t('Them and their videos, as a graph')"><Icon name="share" :size="14" />{{ $t("In Connections") }}</RouterLink>
            <a v-for="l in linkedSites.filter((x) => x.profile?.url)" :key="l.site" :href="l.profile.url" target="_blank" rel="noopener noreferrer" class="btn btn-sm"><Icon name="external" :size="14" />{{ l.label }}</a>
            <a v-for="(url, site) in p?.links || {}" :key="site" :href="url" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-sm">{{ site }}</a>
            <a v-if="prof.babepedia" :href="prof.babepedia.url" target="_blank" rel="noopener noreferrer nofollow" class="btn btn-sm"
               :title="prof.babepedia.status === 'challenged' || prof.babepedia.status === 'error' ? prof.babepedia.note : ''"><Icon name="external" :size="14" />{{ "Babepedia" /* i18n-ignore */ }}<span
               v-if="prof.babepedia.status === 'challenged' || prof.babepedia.status === 'error'" class="warn-dot" aria-hidden="true">!</span></a>
            <a v-for="l in localLinks" :key="l.url" :href="l.url" target="_blank" rel="noopener noreferrer nofollow" class="btn btn-ghost btn-sm"><Icon name="external" :size="13" />{{ l.label }}</a>
            <button v-if="canManage && local" class="btn btn-ghost btn-sm" @click="editingDetails = !editingDetails"><Icon name="edit" :size="14" />{{ $t("Edit details") }}</button>
            <button v-if="canManage && owner" class="btn btn-ghost btn-sm" :title="$t('Pick which of the sites\' photos to show, and the part of each')"
                    @click="choosing = true"><Icon name="image" :size="14" />{{ owner.photos_chosen ? $t("Photos chosen by you") : $t("Choose photos") }}</button>
            <button v-if="canManage && owner && !owner.custom_photos?.length" class="btn btn-ghost btn-sm" @click="showPhotos = !showPhotos">
              <Icon name="plus" :size="14" />{{ $t("Add your photo") }}</button>
            <span v-if="canManage && !p && prof.local" class="gender" role="group" :aria-label="$t('Gender')">
              <span class="muted small" :title="$t('Badge colour, and the placeholder picture without a photo')">{{ $t("Gender") }}</span>
              <button v-for="g in ['female', 'male', 'trans']" :key="g" class="btn btn-sm" :class="{ 'btn-primary': prof.local.gender === g }"
                      :disabled="busy === 'gender'" @click="setGender(g)">{{ { female: $t("Female"), male: $t("Male"), trans: $t("Trans") }[g] }}</button>
            </span>
            <button v-if="canManage && prof.status !== 'unknown'" class="btn btn-ghost btn-sm" @click="findingBp = !findingBp">{{ prof.babepedia ? $t("Babepedia link…") : $t("Link Babepedia…") }}</button>
            <button v-if="canNames && prof.names?.length" class="btn btn-ghost btn-sm" :title="$t('This is someone you already have: merge all their names into that performer')"
                    @click="merging = !merging">{{ $t("Merge into…") }}</button>
          </div>
        </div>
      </header>

      <PerformerDetailsForm v-if="editingDetails && local" :name="props.name" :details="local.details" @saved="editingDetails = false; load()" @cancel="editingDetails = false" />
      <SitesPanel v-if="prof.status !== 'unknown' && prof.sites?.length" :name="props.name" :sites="prof.sites" :can-manage="canManage" @changed="load" />
      <PerformerMerge v-if="canNames && merging" :name="props.name" :names="(prof.names || []).map((n) => n.name)" @done="merged" />
      <BabepediaPanel v-if="canManage && findingBp && prof.status !== 'unknown'" :name="props.name" :info="prof.babepedia" :found="prof.babepedia_found || ''" @changed="load" />
      <PhotoChooser v-if="choosing && owner" :performer-id="owner.id" :name="prof.name" @close="choosing = false" @changed="load" />
      <PerformerPhotos v-if="canManage && owner && (showPhotos || owner.custom_photos?.length)" :performer="owner" :several="!p" @changed="load" />


      <section v-if="shownBio" class="card panel">
        <h3 class="sub">{{ $t("Bio") }}</h3>
        <p class="bio" :class="{ clamp: longBio && !showBio }">{{ shownBio }}</p>
        <button v-if="longBio" class="btn btn-ghost btn-sm more" @click="showBio = !showBio">{{ showBio ? $t("Show less") : $t("Show more") }}</button>
      </section>

      <section v-if="otherNames.length" class="card panel">
        <h3 class="sub">{{ $t("Names in your library") }}</h3>
        <p class="muted small">{{ prof.merge_aliases ? $t("These names are shown as {name}. If one is someone else, split it off.", { name: prof.name })
          : $t("These names belong to {name} (merging aliases is off in Server Settings → Performers, so they keep their own names). If one is someone else, split it off.", { name: prof.name }) }}</p>
        <ul class="names">
          <li v-for="n in prof.names" :key="n.name">
            <span>{{ n.name }}</span><span class="muted small">{{ $tn("{n} video", "{n} videos", n.videos) }}{{ n.main ? " · " + $t("main name") : n.source === "manual" ? " · " + $t("linked by hand") : "" }}</span>
            <button v-if="canManage && !n.main" class="btn btn-ghost btn-sm" :disabled="busy === n.name" @click="split(n)">{{ $t("Someone else — split off") }}</button>
          </li>
        </ul>
      </section>

      <section v-if="prof.similar.length" class="card panel">
        <h3 class="sub">{{ $t("Similar performers you have") }}</h3>
        <div class="similar">
          <RouterLink v-for="s in prof.similar" :key="s.name" :to="{ name: 'performer', params: { name: s.name } }" class="sim">
            <img v-if="s.photo" :src="s.photo" alt="" loading="lazy" @error="s.photo = null"><span v-else class="small-ph"><PerformerPlaceholder :gender="s.gender" /></span>
            <span>{{ s.name }}</span>
          </RouterLink>
        </div>
      </section>

      <FaceVideos :name="props.name" />

      <section class="vids">
        <h3 class="sub">{{ $t("Videos ({n})", { n: videos?.total ?? "…" }) }}</h3>
        <div v-if="videos?.items?.length" class="grid"><VideoCard v-for="v in videos.items" :key="v.id" :item="v" /></div>
        <p v-else-if="videos" class="muted">{{ $t("No downloaded videos with this performer yet.") }}</p>
        <button v-if="videos && videos.total > videos.items.length" class="btn btn-sm" @click="inLibrary">{{ $t("All {n} in the library", { n: videos.total }) }}</button>
      </section>
    </template>
  </div>
</template>

<style scoped>
.head { display: flex; gap: 1.25rem; padding: 1.125rem; align-items: flex-start; }
.nophoto { display: grid; place-items: center; color: var(--text-dim); background: var(--panel-2); }
.head-text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.5rem; }
.head-text h1 { font-size: 1.6rem; }
.dis { font-size: 1rem; font-weight: 400; }
.head-text p { margin: 0; }
.small { font-size: 0.8rem; }
.facts { display: grid; grid-template-columns: repeat(auto-fill, minmax(11rem, 1fr)); gap: 0.375rem 1rem; margin: 0.25rem 0; font-size: 0.84rem; }
.facts dt { color: var(--text-dim); font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.04em; }
.facts dd { margin: 0; overflow-wrap: anywhere; }
.fact { display: flex; flex-direction: column; gap: 0.1rem; min-width: 0; }
.actions { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.25rem; }
.sub { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-dim); margin: 0; }
.bio { margin: 0; white-space: pre-line; font-size: 0.875rem; color: var(--text-2); }
.bio.clamp { display: -webkit-box; -webkit-line-clamp: 5; -webkit-box-orient: vertical; overflow: hidden; }
.more { align-self: flex-start; }
.names { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.25rem; }
.names li { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; font-size: 0.875rem; }
.similar { display: flex; gap: 0.75rem; flex-wrap: wrap; }
.sim { display: flex; flex-direction: column; align-items: center; gap: 0.25rem; width: 6rem; text-align: center; font-size: 0.8rem; color: var(--text); text-decoration: none; }
.sim img, .small-ph { width: 4.5rem; height: 4.5rem; border-radius: 50%; object-fit: cover; }
.small-ph { display: block; overflow: hidden; }
.gender { display: inline-flex; align-items: center; gap: 0.3rem; margin-inline-start: 0.25rem; }
.vids { display: flex; flex-direction: column; gap: 0.75rem; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(15.625rem, 1fr)); gap: 1.375rem 1rem; }
@media (max-width: 40rem) {
  .head { flex-direction: column; align-items: center; text-align: center; }
  .actions { justify-content: center; }
  .facts { width: 100%; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .grid { grid-template-columns: repeat(auto-fill, minmax(min(100%, 13.75rem), 1fr)); }
}
.fav-btn.on { color: var(--chip-female, #ec4899); border-color: currentColor; }
.warn-dot { margin-inline-start: 0.3rem; width: 1rem; height: 1rem; border-radius: 50%; background: var(--warning); color: #000; font-size: 0.7rem; font-weight: 800; display: inline-grid; place-items: center; }
</style>
