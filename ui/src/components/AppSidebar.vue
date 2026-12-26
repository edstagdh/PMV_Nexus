<script setup>
import { t } from "../lib/i18n.js";
import { PORTAL_TABS } from "../lib/portalTabs.js";
import { computed } from "vue";
import { useRoute } from "vue-router";
import { lastLibraryLocation } from "../lib/nav.js";
import Icon from "./Icon.vue";
import AppLogo from "./AppLogo.vue";
import { session, savePref, hasPermission, isAdmin, logout } from "../stores/session.js";
import { live } from "../stores/live.js";
import { discover } from "../lib/discover.js";

// 3.2.0: from another page, Library returns to the library as you left it (filters,
// page -- what the video page's Back button did); in the library it starts afresh.
const route = useRoute();
const libraryLink = computed(() => (route.name === "library" ? "/" : lastLibraryLocation()));
import NotificationBell from "./NotificationBell.vue";

defineProps({ open: Boolean });
const emit = defineEmits(["close", "add"]);

const taskCount = computed(() => {
  const tasks = live.summary?.tasks;
  return tasks ? tasks.active_total + tasks.queued_total : 0;
});
// 4.5.0: how many videos are being played right now (Currently Playing's badge; never who)
const playingCount = computed(() => live.summary?.playing || 0);
const collapsed = computed(() => session.prefs.sidebarCollapsed);
// 4.2.0: My Settings -> Appearance -> Sidebar density (0-20 % tighter)
const density = computed(() => ({ "--sb-k": String(1 - (session.prefs.sidebarCompact ?? 10) / 100) }));
const adminFolded = computed(() => session.prefs.adminFolded);
// The "Server" section: Tasks, Management (whose tabs are Users, Duplicates,
// Maintenance, Scheduler, Backups, Stats, Logs and Tools --
// views/admin/AdminPortalView.vue) and the server's Settings
// (views/admin/ServerSettingsView.vue). Personal settings stay at the bottom.
const ADMIN_LINKS = [
  { to: "/tasks", label: t("Tasks"), icon: "tasks", permission: "tasks.view", count: true },
  { to: "/admin/portal", label: t("Management"), icon: "admin", anyOf: PORTAL_TABS.flatMap((tab) => (tab.admin ? ["*"] : [tab.permission].flat())) },
  { to: "/admin/server", label: t("Settings"), title: t("Server Settings"), icon: "server", admin: true },
];
const adminLinks = computed(() => ADMIN_LINKS.filter((l) => (l.admin ? isAdmin() : l.anyOf ? isAdmin() || l.anyOf.some(hasPermission) : hasPermission(l.permission))));

function nav(fn) { emit("close"); fn?.(); }
</script>

<template>
  <div v-if="open" class="nav-overlay" @click="emit('close')" />
  <aside class="sidebar scroll-thin" :class="{ open, collapsed }" :style="density">
    <div class="brand">
      <AppLogo size="2rem" />
      <div class="brand-text">
        <div class="brand-name">PMV</div>
        <div class="brand-sub">Nexus <span v-if="live.version">v{{ live.version }}</span></div>
      </div>
      <span class="side-bell"><NotificationBell compact /></span>
      <button class="btn btn-ghost btn-icon btn-sm collapse-btn" :title="collapsed ? $t('Expand sidebar') : $t('Collapse sidebar')"
              @click="savePref('sidebarCollapsed', !collapsed)"><Icon name="sidebar" /></button>
    </div>

    <div v-if="hasPermission('videos.add') || hasPermission('videos.upload')" class="add-group">
      <button v-if="hasPermission('videos.add')" class="btn btn-primary add-btn" :title="$t('Add videos')" @click="nav(() => emit('add'))">
        <Icon name="plus" /><span class="label">{{ $t("Add videos") }}</span>
      </button>
      <router-link v-if="hasPermission('videos.upload')" to="/upload" class="btn btn-primary add-btn" :title="$t('Upload a video from this computer')" @click="nav()">
        <Icon name="upload" /><span class="label">{{ $t("Upload") }}</span>
      </router-link>
    </div>

    <nav class="nav">
      <!-- 4.2.0: the library's section, named after the machine the app runs on -->
      <div class="nav-section nav-head" :title="live.host ? $t('This PMV Nexus runs on {host}', { host: live.host }) : undefined">
        <span>{{ live.host ? $t("Library · {host}", { host: live.host }) : $t("Library") }}</span>
      </div>
      <router-link :to="libraryLink" class="nav-item" :class="{ active: route.name === 'library' }" :title="$t('Library')" @click="nav()">
        <Icon name="library" /><span class="label">{{ $t("Library") }}</span>
        <span v-if="live.summary" class="nav-count muted">{{ live.summary.done_count }}</span>
      </router-link>
      <button class="nav-item" :title="$t('Discover a random video')" @click="nav(discover)">
        <Icon name="dice" /><span class="label">{{ $t("Discover") }}</span>
      </button>
      <router-link to="/playlists" class="nav-item" :class="{ active: $route.name === 'playlist' }" active-class="active" :title="$t('Playlists')" @click="nav()">
        <Icon name="playlist" /><span class="label">{{ $t("Playlists") }}</span>
      </router-link>
      <router-link to="/performers" class="nav-item" :class="{ active: $route.name === 'performer' }" active-class="active" :title="$t('Performers')" @click="nav()">
        <Icon name="user" /><span class="label">{{ $t("Performers") }}</span>
      </router-link>
      <router-link :to="{ name: 'wall' }" class="nav-item" active-class="active" :title="$t('Connections')" @click="nav()">
        <Icon name="share" /><span class="label">{{ $t("Connections") }}</span>
      </router-link>
      <router-link :to="{ name: 'posters' }" class="nav-item" active-class="active" :title="$t('Mosaic view')" @click="nav()">
        <Icon name="posters" /><span class="label">{{ $t("Mosaic") }}</span>
      </router-link>
      <router-link v-if="hasPermission('radar.view')" to="/radar" class="nav-item" active-class="active" :title="$t('Radar')" @click="nav()">
        <Icon name="radar" /><span class="label">{{ $t("Radar") }}</span>
      </router-link>
      <router-link v-if="hasPermission('live.view')" to="/playing" class="nav-item" active-class="active" :title="$t('Currently Playing')" @click="nav()">
        <Icon name="play" /><span class="label">{{ $t("Currently Playing") }}</span>
        <span v-if="playingCount" class="count-pill playing-pill" :title="$tn('{n} video playing', '{n} videos playing', playingCount)">{{ playingCount }}</span>
      </router-link>
      <template v-if="adminLinks.length">
        <button class="nav-section nav-head section-toggle" :aria-expanded="!adminFolded" @click="savePref('adminFolded', !adminFolded)">
          <span>{{ $t("Server") }}</span><Icon name="chevron" :size="14" :class="{ folded: adminFolded }" />
        </button>
        <template v-if="!adminFolded || collapsed">
          <router-link v-for="l in adminLinks" :key="l.to" :to="l.to" class="nav-item" active-class="active" :title="l.title || l.label" @click="nav()">
            <Icon :name="l.icon" /><span class="label">{{ l.label }}</span>
            <span v-if="l.count && taskCount" class="count-pill">{{ taskCount }}</span>
          </router-link>
        </template>
        <!-- Folded: Tasks still shows while something is running, so it isn't missed. -->
        <router-link v-else-if="taskCount && hasPermission('tasks.view')" to="/tasks" class="nav-item" active-class="active" :title="$t('Tasks')" @click="nav()">
          <Icon name="tasks" /><span class="label">{{ $t("Tasks") }}</span><span class="count-pill">{{ taskCount }}</span>
        </router-link>
      </template>
    </nav>

    <div class="sidebar-foot">
      <router-link :to="{ name: 'help', params: { tab: 'guide' } }" class="nav-item" :class="{ active: $route.name === 'help' }" :title="$t('Help')" @click="nav()">
        <Icon name="help" /><span class="label">{{ $t("Help") }}</span>
      </router-link>
      <router-link to="/settings" class="nav-item" active-class="active" :title="$t('My Settings')" @click="nav()">
        <Icon name="settings" /><span class="label">{{ $t("My Settings") }}</span>
      </router-link>
      <button class="nav-item" :title="$t('Sign out ({name})', { name: session.user?.username })" @click="logout">
        <Icon name="logout" /><span class="label">{{ $t("Sign out") }} <span class="muted">· {{ session.user?.username }}</span></span>
      </button>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  --sb-k: 0.9;   /* 4.2.0: density, from My Settings (1 = as before 4.2.0) */
  position: fixed; inset-block: 0 0; inset-inline: 0 auto; z-index: 40; width: var(--sidebar-w);
  display: flex; flex-direction: column; gap: calc(0.875rem * var(--sb-k)); padding: calc(0.875rem * var(--sb-k)) 0.75rem;
  background: var(--bg-elev); border-inline-end: 1px solid var(--border); overflow-y: auto;
  transition: width 0.2s var(--ease), transform 0.2s var(--ease);
}
.brand { display: flex; align-items: center; gap: 0.625rem; padding: 2px 0.25rem; }
.brand-text { min-width: 0; flex: 1; }
.brand-name { font-weight: 750; font-size: 0.9375rem; letter-spacing: -0.01em; }
.brand-sub { font-size: 0.6875rem; color: var(--text-dim); }
/* The sidebar scrolls instead of squeezing its parts when the Admin list is open. */
.sidebar > * { flex-shrink: 0; }
.add-group { display: flex; flex-direction: column; gap: 0.375rem; }
.add-btn { width: 100%; height: calc(2.375rem * var(--sb-k)); text-decoration: none; }
.add-btn:hover { text-decoration: none; }
.nav { display: flex; flex-direction: column; gap: 2px; }
.nav-section { margin: calc(0.75rem * var(--sb-k)) 0.625rem 0.25rem; font-size: 0.6875rem; font-weight: 650; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-dim); }
/* 4.2.0: the section headers stand out (Library · <host>, Server) */
.nav-head { margin-inline: 0; padding: calc(0.3rem * var(--sb-k)) 0.625rem; border-radius: var(--radius-sm); color: var(--accent);
  background: color-mix(in srgb, var(--accent) 9%, transparent); font-weight: 750; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nav > .nav-head:first-child { margin-top: 0; }
.nav-item {
  display: flex; align-items: center; gap: 0.75rem; width: 100%; height: calc(2.375rem * var(--sb-k)); padding: 0 0.625rem;
  border: 0; border-radius: var(--radius); background: none; color: var(--text-2);
  font: 550 calc(0.875rem * (1 + var(--sb-k)) / 2) var(--font); text-align: start; cursor: pointer; text-decoration: none;
}
.nav-item:hover { background: var(--panel-2); color: var(--text); text-decoration: none; }
.nav-item.active { background: var(--accent-soft); color: var(--accent); }
.nav-item .label { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nav-count { font-size: 0.75rem; }
.section-toggle { display: flex; align-items: center; justify-content: space-between; border: 0; background: none; cursor: pointer; padding: 0; font-family: var(--font); }
.section-toggle:hover { color: var(--accent-hover); }
.section-toggle.nav-head { width: 100%; padding: calc(0.3rem * var(--sb-k)) 0.625rem; }
.section-toggle .icon { transition: transform 0.15s var(--ease); }
.section-toggle .icon.folded { transform: rotate(-90deg); }
.sidebar-foot { margin-top: auto; display: flex; flex-direction: column; gap: 2px; border-top: 1px solid var(--border); padding-top: calc(0.625rem * var(--sb-k)); }

/* collapsed: icons only */
.sidebar.collapsed { width: var(--sidebar-w-collapsed); }
.sidebar.collapsed .brand-text, .sidebar.collapsed .label, .sidebar.collapsed .nav-count,
.sidebar.collapsed .nav-section { display: none; }
.sidebar.collapsed .brand { flex-direction: column; }
.sidebar.collapsed .nav-item { justify-content: center; padding: 0; position: relative; }
.playing-pill { background: var(--success, #22c55e); animation: playing-pulse 2s ease-in-out infinite; }
@keyframes playing-pulse { 50% { box-shadow: 0 0 0 0.25rem color-mix(in srgb, var(--success, #22c55e) 25%, transparent); } }
@media (prefers-reduced-motion: reduce) { .playing-pill { animation: none; } }
.sidebar.collapsed .count-pill { position: absolute; top: 2px; inset-inline-end: 0.25rem; min-width: 1rem; height: 1rem; line-height: 1rem; font-size: 0.625rem; padding: 0 0.25rem; }
.sidebar.collapsed .add-btn { padding: 0; }

.nav-overlay { display: none; }
@media (max-width: 56.25rem) {
  .sidebar, .sidebar.collapsed { width: 16.5rem; transform: translateX(calc(-100% * var(--dir-x))); box-shadow: var(--shadow); }
  .sidebar.open { transform: none; }
  .sidebar.collapsed .brand-text, .sidebar.collapsed .label, .sidebar.collapsed .nav-count, .sidebar.collapsed .nav-section { display: revert; }
  .sidebar.collapsed .brand { flex-direction: row; }
  .sidebar.collapsed .nav-item { justify-content: flex-start; padding: 0 0.625rem; }
  .collapse-btn { display: none; }
  .side-bell { display: none; }  /* the mobile bar has the bell */
  .nav-overlay { display: block; position: fixed; inset: 0; z-index: 39; background: var(--overlay); }
}
</style>
