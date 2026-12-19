<script setup>
// Management -> Backups -> Go back to an earlier version (4.0.0, backend/rollback.py): the versions
// this install can go back to (a backup made right before updating from them), with their
// installers on GitHub, and how to start it (it runs outside the app: the app is closed meanwhile).
import { t } from "../../lib/i18n.js";
import { ref, onMounted } from "vue";
import { api } from "../../lib/api.js";
import { formatDateTime } from "../../lib/format.js";

const info = ref(null);
const error = ref("");
onMounted(async () => {
  try { info.value = await api("/api/backups/rollback"); } catch (err) { error.value = err.message || t("Couldn't load it"); }
});
</script>

<template>
  <section class="card panel">
    <h2>{{ $t("Go back to an earlier version") }}</h2>
    <p class="help-text">{{ $t("If an update doesn't work for you, PMV Nexus can go back to the version you had before: it closes the app, puts back the backup made right before that update (so the library is as that version left it), and installs that version again. What changed after the update — videos added to the library, ratings, playlists — isn't in that backup; new video files stay on disk and can be added back with Maintenance → Untracked files. The newest {n} backups made before updates are always kept for this, whatever the days above say.", { n: info?.keep_newest || 3 }) }}</p>
    <p v-if="error" class="error-text">{{ error }}</p>
    <template v-else-if="info">
      <p v-if="info.error" class="muted small">{{ info.error }} — {{ $t("the backups are listed anyway; get the installer from the releases page.") }}</p>
      <div v-if="info.versions.length" class="table-wrap">
        <table class="data-table">
          <thead><tr><th>{{ $t("Version") }}</th><th>{{ $t("Backup made") }}</th><th>{{ $t("Installer") }}</th></tr></thead>
          <tbody>
            <tr v-for="v in info.versions" :key="v.version">
              <td><strong>{{ v.version }}</strong></td>
              <td>{{ formatDateTime(v.created_at) }}<div class="muted small">{{ $t("before updating to {v}", { v: v.updated_to || "?" }) }}</div></td>
              <td>
                <a v-if="v.release?.setup" :href="v.release.setup" target="_blank" rel="noopener noreferrer">{{ $t("Setup for Windows") }}</a>
                <a v-if="v.release?.url" :href="v.release.url" target="_blank" rel="noopener noreferrer" class="sep">{{ $t("Release page") }}</a>
                <span v-if="!v.release" class="muted">{{ $t("not found on GitHub") }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="muted">{{ $t("There's no earlier version to go back to yet: it needs a backup made by the installer before an update (the switch above), and there's none from an older version.") }}</p>
      <div class="how">
        <strong>{{ $t("How to start it") }}</strong>
        <ul>
          <li>{{ $t("Windows: Start menu → PMV Nexus → “Roll back PMV Nexus” (on the computer PMV Nexus is installed on). It asks which version, closes the app, puts the backup back, then downloads and starts that version's Setup.") }}</li>
          <li>{{ $t("Linux: in the app's folder, run ./install.sh --rollback") }}</li>
        </ul>
        <small class="muted">{{ $t("It works even when the app itself doesn't start. All releases:") }} <a :href="info.releases_url" target="_blank" rel="noopener noreferrer">{{ info.releases_url }}</a></small>
      </div>
    </template>
    <div v-else class="skeleton" style="height: 4rem; border-radius: var(--radius)" />
  </section>
</template>

<style scoped>
.sep { margin-inline-start: 0.75rem; }
.how { margin-top: 0.75rem; }
.how ul { margin: 0.35rem 0 0.5rem; padding-inline-start: 1.25rem; }
</style>
