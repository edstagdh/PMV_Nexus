// Who is signed in, their permissions and per-user interface preferences.
// Preferences are saved to the account (/api/me/settings: "theme", shared
// with the classic interface, plus one "ui" object for everything else), so
// they follow the user to any browser or device.
import { reactive } from "vue";
import { api } from "../lib/api.js";
import { i18n, pickLanguage, setLanguage } from "../lib/i18n.js";

const THEMES = ["midnight", "slate", "daylight"];
const VIEWS = ["grid", "list", "table"];
// Multiples of 30, so full rows fit both 5 per row (sidebar open) and 6 (collapsed).
const PAGE_SIZES = [30, 60, 90, 120];
const PERFORMER_PAGE_SIZES = [60, 120, 240, 480];   // 3.14.0 the Performers page (smaller cards)
const SORT_KEYS = ["download_datetime", "upload_date", "title", "creator", "ratings", "views", "tech_duration", "tech_filesize", "tech_resolution", "fav_performers", "random"];
export const WALL_DETAILS = ["length", "quality", "size", "codec", "rating", "views", "likes", "uploaded", "added", "plays", "tags", "music", "description"]; // 3.9.3 the wall panel's video facts
// 4.2.0: the Radar's sorts (views/RadarView.vue SORTS)
export const RADAR_SORTS = ["newest", "oldest", "found", "views", "likes", "rating", "longest", "shortest", "title", "uploader"];
const WALL_PICKS = ["random", "unwatched", "favorites", "most_watched", "highest_rated", "most_viewed", "most_liked", "newest"]; // lib/wallPick.js
export const OPTIONAL_BADGES = ["codec", "filesize", "orientation", "rating", "gone", "favorite", "status"];
// Badges on the small related-video thumbnails. The bottom row has room for
// RELATED_BADGE_MAX; rating and 💀 sit in the top corners and don't count.
export const RELATED_BADGES_BOTTOM = ["duration", "quality", "codec", "filesize"];
export const RELATED_BADGES_TOP = ["rating", "gone", "favorite"];
export const RELATED_BADGES = [...RELATED_BADGES_BOTTOM, ...RELATED_BADGES_TOP];
export const RELATED_BADGE_MAX = 3;
const HEX = /^#[0-9a-f]{6}$/i;
const LANG_CODE = /^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$/;
const CUSTOM_BASES = ["midnight", "daylight"];

export const DEFAULT_UI = Object.freeze({
  view: "grid",
  pageSize: 60,
  performersPageSize: 120,  // 3.14.0 the Performers page, per page
  textScale: 110,
  badges: { codec: true, filesize: true, orientation: true, rating: true, gone: true, favorite: true, status: true },
  goneColor: "#dc2626",
  backMode: "library",          // "library" | "history"
  groupCodecs: true,            // Library filters: one entry per codec ("AV1"), not per version ("AV1 (Main@L4.0)")
  suggestKeepOpen: true,        // Edit details: suggestion list stays open after picking a value
  miniPlayer: true,             // keep playing in the floating mini-player after leaving a video page
  abRepeat: false,              // player: an A-B button to repeat one part of a video (2.18.0)
  resumePlayback: true,         // continue a video where I left off (2.24.0)
  videoFrames: false,           // the row of frames under the player, click to jump (3.2.0; off: the seekbar previews do it)
  savedSearches: [],             // 3.5.0: [{name, query}] -- Library -> Saved (components/SavedSearches.vue)
  tabOrder: {},                 // your order of the tabs, per page: {portal: [keys], server: [keys]} (3.4.0, lib/tabOrder.js)
  frameSearch: null,            // Search this frame: [{name, url, field}]; null = Google Lens (lib/frameSearch.js)
  rememberVolume: true,         // each browser keeps the volume you last set (3.2.0)
  startVolume: 10,              // % -- a new browser, or every video when rememberVolume is off
  watchedBar: true,             // thin "how far I got" line on thumbnails (2.24.0)
  panicKeys: [],                // [{code, label}] (max 3) pressed together: stop and show an empty page (2.24.0)
  touchSides: "swipe",
  language: "",                 // 3.7.0: language code ("" = the server's default; lib/i18n.js)          // phones in fullscreen: "swipe" brightness/volume on the sides, or "seek" double-tap (2.19.0)
  // Pop-up toasts for background updates, by group (stores/notifications.js).
  toasts: { download: true, reencode: true, upload: true, job: true, duplicate: true, radar: true },
  defaultSort: "download_datetime",
  defaultDir: "desc",
  tablePreviewScale: 200,
  relatedCount: 15,
  relatedOrder: "best",   // 3.9.0: "best" matches first, or "random" among all related ones
  // 4.0.0 Radar (views/RadarView.vue): its own colours, sort, hover clips, playing when opened
  radarTheme: "teal", radarSort: "newest", radarHover: true, radarPlayOnOpen: false,
  radarView: "grid",      // 4.2.0: "grid" | "table"
  schedulerView: "cards", // 4.2.0 Management -> Scheduler: "cards" | "table" | "calendar"
  sidebarCompact: 10,     // 4.2.0: how much tighter the sidebar is, 0-20 %
  filtersBg: "lighter",   // 4.2.0 the library's Filters panel: lighter | darker | accent | same | custom
  filtersBgColor: "#2a3040",
  // 4.0.0 Poster wall (views/PosterWallView.vue)
  postersSize: 300, postersShape: "wide", postersTitles: true, postersPreview: true, postersPreviewDelay: 600,
  postersEnter: "page", postersOrder: "filters", postersMax: 2000, postersSpeed: 3, postersHideUi: 4,
  playlistPlay: "order",  // 3.17.0: Play on the Playlists page: "order" (as it is) or "shuffle"
  queueCollapsed: false,  // 3.17.0: the playlist beside the player, folded to its header
  // 3.13.0: the video page's "Faces found" and "Shares scenes with": "open" | "collapsed" | "hidden"
  videoFaces: "collapsed",
  videoFacesPageSize: 6,  // faces waiting for you shown at a time on the video page (1-50)
  sharedScenes: "collapsed",
  // 3.13.0: Management -> Faces
  facesPageSize: 50,      // matches per page (10-500)
  facesPictureSize: 160,  // px of the pictures (96 / 160 / 240 / 320)
  facesMinScore: 0,       // matches below this score aren't shown (0-100)
  facesSort: "score",     // score | performer | video | found | faces | time
  facesDesc: true,
  wallPick: "random",     // 3.9.1 what The Wall's Random button picks: lib/wallPick.js PICK_MODES
  wallPickAnimate: true,  // ... with the search-and-zoom animation (else straight to the video)
  wallPickSeconds: 4,     // ... how long the animation takes (2-12 s)
  wallZoomStep: 1,        // 3.9.2: % per mouse-wheel step on the wall (1-20; Shift x5)
  wallZoomStart: 100,     // 3.9.2: % the wall opens at (100 = everything fits; 25-400)
  wallStartView: "last",   // 3.9.2 The Wall opens in: last used / 3d / 2d (only with wallAllow2d)
  wallAllow2d: false,      // 3.14.0: the 3D / 2D switch shown (off: always 3D, unless the browser can't)
  wallStartWith: "last",   // 3.14.0 what the dots are when it opens: last used / performers / tags
  wallTagCommon: 50,       // 3.14.0 tags mode: tags on more than this % of the videos are left out (100 = none)
  wallTagMin: 3,           // 3.14.0 tags mode: tags on fewer videos than this are left out
  wallPanel: true,         // side panel open when it opens (wide screens)
  wallMinShared: 0,        // "Shared videos at least" to start with; 0 = auto
  wallWithCo: false,       // "Also who they're with" ticked to start with
  wallMaxVideos: 300,      // videos around one performer, at most
  wallTurnSpeed: 2.5,      // 3D drag-to-turn speed
  wallMovePct: 100,        // 3.9.3: right-drag / two fingers move it this % of the pointer's way (3D)
  wallArrows: "fly",       // 3.9.3 arrow keys: "fly" (up/down forward/back, left/right sideways) | "move" | "turn"
  wallDblClick: "none",    // 3.9.3 double-click a picture: "none" | "same" (open here) | "new" (new tab)
  wallHoverGrow: true,     // 3.9.3 the preview takes the picture's size when that's bigger
  wallHoverTitle: "over",  // 3.9.4 the preview's title: "over" the video | "under" it
  wallDetails: WALL_DETAILS.slice(),  // 3.9.3 what the panel shows about a video
  wallGlide: 8,            // 3D glide after letting go (0 = stops at once)
  wallKeySpeed: 5,         // arrow-key speed
  wallPictureSize: 100,    // % size of dots and pictures
  wallDetail: 256,         // picture detail, px (sharper = heavier)
  wallLines: 30,           // % line strength
  wallTitles: "zoomed",    // video titles on the 2D wall
  wallBackground: "theme", // background
  wallHover: true,         // hover plays the preview
  wallHoverDelay: 200,     // ms before the preview shows
  wallHoverSize: "m",      // preview card size
  relatedBadges: ["quality", "duration", "rating", "gone"],
  chipColorsOn: true,
  // 3.5.0: performers by gender (female / male / trans / unknown); tags yellow (blue is now male).
  chipColors: { female: "#ec4899", male: "#38bdf8", trans: "#c084fc", unknown: "#94a3b8",
                tag: "#eab308", music: "#22c55e", creator: "#f97316" },
  // A custom theme starts from a dark or light base and overrides four colours;
  // the rest (borders, hover, dimmed text) are derived from them.
  customTheme: { enabled: false, base: "midnight", bg: "#0b0b0d", panel: "#17171b", text: "#f2f2f3", accent: "#f97316" },
});

export const PREF_OPTIONS = { THEMES, VIEWS, PAGE_SIZES, PERFORMER_PAGE_SIZES, SORT_KEYS, CUSTOM_BASES };

const clampNum = (v, min, max, fallback) => (Number.isFinite(Number(v)) ? Math.min(max, Math.max(min, Number(v))) : fallback);
const pick = (v, allowed, fallback) => (allowed.includes(v) ? v : allowed.includes(Number(v)) ? Number(v) : fallback); // 3.9.2

/** Accepts whatever was saved (possibly by an older version) and returns a complete, valid object. */
export function normalizeUi(raw) {
  const r = raw && typeof raw === "object" ? raw : {};
  const badges = { ...DEFAULT_UI.badges };
  for (const k of OPTIONAL_BADGES) if (typeof r.badges?.[k] === "boolean") badges[k] = r.badges[k];
  return {
    view: VIEWS.includes(r.view) ? r.view : DEFAULT_UI.view,
    pageSize: nearestPageSize(r.pageSize),
    performersPageSize: pick(Number(r.performersPageSize), PERFORMER_PAGE_SIZES, DEFAULT_UI.performersPageSize),
    textScale: clampNum(r.textScale, 80, 150, DEFAULT_UI.textScale),
    badges,
    goneColor: HEX.test(r.goneColor || "") ? r.goneColor : DEFAULT_UI.goneColor,
    backMode: r.backMode === "history" ? "history" : "library",
    suggestKeepOpen: typeof r.suggestKeepOpen === "boolean" ? r.suggestKeepOpen : DEFAULT_UI.suggestKeepOpen,
    groupCodecs: typeof r.groupCodecs === "boolean" ? r.groupCodecs : DEFAULT_UI.groupCodecs,
    miniPlayer: typeof r.miniPlayer === "boolean" ? r.miniPlayer : DEFAULT_UI.miniPlayer,
    abRepeat: r.abRepeat === true,
    touchSides: r.touchSides === "seek" ? "seek" : "swipe",
    resumePlayback: r.resumePlayback !== false,
    videoFrames: r.videoFrames === true,
    frameSearch: Array.isArray(r.frameSearch) ? r.frameSearch : null,
    savedSearches: (Array.isArray(r.savedSearches) ? r.savedSearches : [])
      .filter((x) => x && typeof x.name === "string" && x.name.trim() && x.query && typeof x.query === "object")
      .map((x) => ({ name: x.name.trim().slice(0, 80), query: Object.fromEntries(Object.entries(x.query)
        .filter(([k, v]) => /^[a-z]{1,12}$/.test(k) && (typeof v === "string" || (Array.isArray(v) && v.every((e) => typeof e === "string"))))) }))
      .slice(0, 50),
    tabOrder: Object.fromEntries(Object.entries(r.tabOrder && typeof r.tabOrder === "object" ? r.tabOrder : {})
      .filter(([page, keys]) => /^[a-z]{1,20}$/.test(page) && Array.isArray(keys))
      .map(([page, keys]) => [page, [...new Set(keys.filter((k) => typeof k === "string" && /^[a-z_-]{1,30}$/.test(k)))].slice(0, 30)])),
    rememberVolume: r.rememberVolume !== false,
    startVolume: clampNum(r.startVolume, 0, 100, DEFAULT_UI.startVolume),
    language: typeof r.language === "string" && LANG_CODE.test(r.language) ? r.language : "",
    watchedBar: r.watchedBar !== false,
    panicKeys: Array.isArray(r.panicKeys)
      ? r.panicKeys.filter((k) => k && typeof k.code === "string" && k.code.length <= 32).slice(0, 3)
        .map((k) => ({ code: k.code, label: String(k.label || k.code).slice(0, 16) }))
      : [],
    toasts: Object.fromEntries(Object.entries(DEFAULT_UI.toasts).map(([k, v]) => [k, typeof r.toasts?.[k] === "boolean" ? r.toasts[k] : v])),
    defaultSort: SORT_KEYS.includes(r.defaultSort) ? r.defaultSort : DEFAULT_UI.defaultSort, // an old "created_at" becomes Date acquired
    defaultDir: r.defaultDir === "asc" ? "asc" : "desc",
    tablePreviewScale: clampNum(r.tablePreviewScale, 100, 400, DEFAULT_UI.tablePreviewScale),
    relatedCount: Math.round(clampNum(r.relatedCount, 0, 40, DEFAULT_UI.relatedCount)),
    relatedOrder: r.relatedOrder === "random" ? "random" : "best",
    radarTheme: ["teal", "violet", "lime", "ocean"].includes(r.radarTheme) ? r.radarTheme : "teal",
    radarSort: RADAR_SORTS.includes(r.radarSort) ? r.radarSort : "newest",
    radarView: r.radarView === "table" ? "table" : "grid",
    schedulerView: pick(r.schedulerView, ["cards", "table", "calendar"], DEFAULT_UI.schedulerView),
    sidebarCompact: Math.round(clampNum(r.sidebarCompact, 0, 20, DEFAULT_UI.sidebarCompact)),
    filtersBg: pick(r.filtersBg, ["lighter", "darker", "accent", "same", "custom"], DEFAULT_UI.filtersBg),
    filtersBgColor: /^#[0-9a-f]{6}$/i.test(r.filtersBgColor || "") ? r.filtersBgColor : DEFAULT_UI.filtersBgColor,
    radarHover: typeof r.radarHover === "boolean" ? r.radarHover : true,
    // 4.1.0: off by default (was radarAutoplay, on): a Radar video waits for you to press play
    radarPlayOnOpen: typeof r.radarPlayOnOpen === "boolean" ? r.radarPlayOnOpen : false,
    postersSize: Math.round(clampNum(r.postersSize, 120, 480, DEFAULT_UI.postersSize)),
    postersShape: ["poster", "wide", "square"].includes(r.postersShape) ? r.postersShape : "wide",
    postersTitles: typeof r.postersTitles === "boolean" ? r.postersTitles : true,
    postersPreview: typeof r.postersPreview === "boolean" ? r.postersPreview : true,
    postersPreviewDelay: Math.round(clampNum(r.postersPreviewDelay, 0, 3000, DEFAULT_UI.postersPreviewDelay)),
    postersEnter: ["page", "play"].includes(r.postersEnter) ? r.postersEnter : "page",
    postersOrder: ["filters", "shuffle"].includes(r.postersOrder) ? r.postersOrder : "filters",
    postersMax: Math.round(clampNum(r.postersMax, 100, 5000, DEFAULT_UI.postersMax)),
    postersSpeed: clampNum(r.postersSpeed, 1, 10, DEFAULT_UI.postersSpeed),
    postersHideUi: Math.round(clampNum(r.postersHideUi, 0, 30, DEFAULT_UI.postersHideUi)),
    playlistPlay: r.playlistPlay === "shuffle" ? "shuffle" : "order",
    queueCollapsed: r.queueCollapsed === true,
    videoFaces: pick(r.videoFaces, ["open", "collapsed", "hidden"], DEFAULT_UI.videoFaces),
    videoFacesPageSize: Math.round(clampNum(r.videoFacesPageSize, 1, 50, DEFAULT_UI.videoFacesPageSize)),
    sharedScenes: pick(r.sharedScenes, ["open", "collapsed", "hidden"], DEFAULT_UI.sharedScenes),
    facesPageSize: Math.round(clampNum(r.facesPageSize, 10, 500, DEFAULT_UI.facesPageSize)),
    facesPictureSize: pick(r.facesPictureSize, [96, 160, 240, 320], DEFAULT_UI.facesPictureSize),
    facesMinScore: Math.round(clampNum(r.facesMinScore, 0, 100, DEFAULT_UI.facesMinScore)),
    facesSort: pick(r.facesSort, ["score", "performer", "video", "found", "faces", "time"], DEFAULT_UI.facesSort),
    facesDesc: typeof r.facesDesc === "boolean" ? r.facesDesc : DEFAULT_UI.facesDesc,
    wallPick: WALL_PICKS.includes(r.wallPick) ? r.wallPick : DEFAULT_UI.wallPick,
    wallPickAnimate: typeof r.wallPickAnimate === "boolean" ? r.wallPickAnimate : DEFAULT_UI.wallPickAnimate,
    wallPickSeconds: clampNum(r.wallPickSeconds, 2, 12, DEFAULT_UI.wallPickSeconds),
    wallZoomStep: clampNum(r.wallZoomStep, 1, 20, DEFAULT_UI.wallZoomStep),
    wallZoomStart: Math.round(clampNum(r.wallZoomStart, 25, 400, DEFAULT_UI.wallZoomStart)),
    wallStartView: pick(r.wallStartView, ["last", "3d", "2d"], DEFAULT_UI.wallStartView),
    wallAllow2d: typeof r.wallAllow2d === "boolean" ? r.wallAllow2d : DEFAULT_UI.wallAllow2d,
    wallStartWith: pick(r.wallStartWith, ["last", "performers", "tags"], DEFAULT_UI.wallStartWith),
    wallTagCommon: Math.round(clampNum(r.wallTagCommon, 10, 100, DEFAULT_UI.wallTagCommon)),
    wallTagMin: Math.round(clampNum(r.wallTagMin, 1, 50, DEFAULT_UI.wallTagMin)),
    wallPanel: typeof r.wallPanel === "boolean" ? r.wallPanel : DEFAULT_UI.wallPanel,
    wallMinShared: Math.round(clampNum(r.wallMinShared, 0, 10, DEFAULT_UI.wallMinShared)),
    wallWithCo: typeof r.wallWithCo === "boolean" ? r.wallWithCo : DEFAULT_UI.wallWithCo,
    wallMaxVideos: Math.round(clampNum(r.wallMaxVideos, 50, 1000, DEFAULT_UI.wallMaxVideos)),
    wallTurnSpeed: clampNum(r.wallTurnSpeed, 0.5, 6, DEFAULT_UI.wallTurnSpeed),
    wallMovePct: Math.round(clampNum(r.wallMovePct, 25, 300, DEFAULT_UI.wallMovePct)),
    wallArrows: pick(r.wallArrows, ["fly", "move", "turn"], DEFAULT_UI.wallArrows),
    wallDblClick: pick(r.wallDblClick, ["none", "same", "new"], DEFAULT_UI.wallDblClick),
    wallHoverGrow: typeof r.wallHoverGrow === "boolean" ? r.wallHoverGrow : DEFAULT_UI.wallHoverGrow,
    wallHoverTitle: pick(r.wallHoverTitle, ["over", "under"], DEFAULT_UI.wallHoverTitle),
    wallDetails: Array.isArray(r.wallDetails) ? WALL_DETAILS.filter((k) => r.wallDetails.includes(k)) : WALL_DETAILS.slice(),
    wallGlide: Math.round(clampNum(r.wallGlide, 0, 10, DEFAULT_UI.wallGlide)),
    wallKeySpeed: Math.round(clampNum(r.wallKeySpeed, 1, 10, DEFAULT_UI.wallKeySpeed)),
    wallPictureSize: Math.round(clampNum(r.wallPictureSize, 50, 200, DEFAULT_UI.wallPictureSize)),
    wallDetail: pick(r.wallDetail, [128, 256, 512], DEFAULT_UI.wallDetail),
    wallLines: Math.round(clampNum(r.wallLines, 10, 100, DEFAULT_UI.wallLines)),
    wallTitles: pick(r.wallTitles, ["zoomed", "always", "never"], DEFAULT_UI.wallTitles),
    wallBackground: pick(r.wallBackground, ["theme", "black"], DEFAULT_UI.wallBackground),
    wallHover: typeof r.wallHover === "boolean" ? r.wallHover : DEFAULT_UI.wallHover,
    wallHoverDelay: Math.round(clampNum(r.wallHoverDelay, 0, 1000, DEFAULT_UI.wallHoverDelay)),
    wallHoverSize: pick(r.wallHoverSize, ["s", "m", "l"], DEFAULT_UI.wallHoverSize),
    relatedBadges: Array.isArray(r.relatedBadges)
      ? [
        ...[...new Set(r.relatedBadges.filter((b) => RELATED_BADGES_BOTTOM.includes(b)))].slice(0, RELATED_BADGE_MAX),
        ...RELATED_BADGES_TOP.filter((b) => r.relatedBadges.includes(b)),
      ]
      : [...DEFAULT_UI.relatedBadges],
    chipColorsOn: typeof r.chipColorsOn === "boolean" ? r.chipColorsOn : DEFAULT_UI.chipColorsOn,
    chipColors: pickColors(oldChipColors(r.chipColors), DEFAULT_UI.chipColors),
    customTheme: {
      ...pickColors(r.customTheme, DEFAULT_UI.customTheme),
      enabled: r.customTheme?.enabled === true,
      base: CUSTOM_BASES.includes(r.customTheme?.base) ? r.customTheme.base : DEFAULT_UI.customTheme.base,
    },
  };
}

/** Older versions offered 24/48/96/192: map those to the closest current size. */
function nearestPageSize(v) {
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0) return DEFAULT_UI.pageSize;
  return PAGE_SIZES.reduce((best, s) => (Math.abs(s - n) < Math.abs(best - n) ? s : best), PAGE_SIZES[0]);
}

/** Before 3.5.0: one "performer" colour (now female's), and tags had male's blue as default. */
function oldChipColors(raw) {
  if (!raw || typeof raw !== "object" || "female" in raw) return raw;
  const out = { ...raw };
  if (raw.performer) out.female = raw.performer;
  if ((raw.tag || "").toLowerCase() === "#38bdf8") delete out.tag;
  return out;
}

function pickColors(raw, defaults) {
  const out = {};
  for (const [k, v] of Object.entries(defaults)) {
    if (typeof v === "string" && v.startsWith("#")) out[k] = HEX.test(raw?.[k] || "") ? raw[k] : v;
  }
  return out;
}

function readCachedUi() {
  try { return normalizeUi(JSON.parse(localStorage.getItem("pmv-ui") || "null")); } catch { return normalizeUi(null); }
}

export const session = reactive({
  ready: false,
  user: null,
  setupRequired: false,
  prefs: {
    theme: localStorage.getItem("pmv-theme") || "midnight",
    sidebarCollapsed: localStorage.getItem("pmv-sidebar") === "collapsed",
    adminFolded: localStorage.getItem("pmv-admin-nav") === "folded",
    ...readCachedUi(),
  },
});

export function hasPermission(permission) {
  const perms = session.user?.permissions || [];
  return perms.includes("*") || perms.includes(permission);
}
export const isAdmin = () => hasPermission("*");
/** True when any one of the permissions is held (a string or a list). */
export const hasAny = (perms) => (Array.isArray(perms) ? perms : [perms]).some(hasPermission);

const CUSTOM_VARS = ["--bg", "--bg-elev", "--panel", "--panel-2", "--panel-hover", "--border", "--border-strong",
  "--text", "--text-2", "--text-dim", "--accent", "--accent-hover", "--accent-soft", "--thumb-bg"];

/** Applies theme, text size and colours to the page. */
export function applyPrefs() {
  const p = session.prefs;
  const root = document.documentElement;
  const custom = p.customTheme?.enabled ? p.customTheme : null;
  root.dataset.theme = custom ? custom.base : THEMES.includes(p.theme) ? p.theme : "midnight";
  CUSTOM_VARS.forEach((v) => root.style.removeProperty(v));
  if (custom) {
    const mix = (a, b, pct) => `color-mix(in srgb, ${a} ${100 - pct}%, ${b})`;
    const { bg, panel, text, accent } = custom;
    const vars = {
      "--bg": bg, "--bg-elev": mix(bg, panel, 50), "--panel": panel,
      "--panel-2": mix(panel, text, 5), "--panel-hover": mix(panel, text, 9),
      "--border": mix(panel, text, 12), "--border-strong": mix(panel, text, 20),
      "--text": text, "--text-2": mix(text, bg, 22), "--text-dim": mix(text, bg, 45),
      "--accent": accent, "--accent-hover": mix(accent, text, 18), "--accent-soft": `color-mix(in srgb, ${accent} 15%, transparent)`,
      "--thumb-bg": mix(bg, text, 6),
    };
    for (const [k, v] of Object.entries(vars)) root.style.setProperty(k, v);
  }
  // All sizes in the interface are in rem, so this one value scales everything.
  root.style.fontSize = `${(16 * p.textScale) / 100}px`;
  root.style.setProperty("--gone-bg", p.goneColor);
  for (const [k, v] of Object.entries(p.chipColors || {})) root.style.setProperty(`--chip-${k}`, v);
  root.classList.toggle("chips-colored", !!p.chipColorsOn);
}
applyPrefs();

function uiSnapshot() {
  const p = session.prefs;
  return normalizeUi({
    view: p.view, pageSize: p.pageSize, performersPageSize: p.performersPageSize, textScale: p.textScale, badges: p.badges, goneColor: p.goneColor,
    backMode: p.backMode, suggestKeepOpen: p.suggestKeepOpen, groupCodecs: p.groupCodecs, miniPlayer: p.miniPlayer, abRepeat: p.abRepeat, touchSides: p.touchSides, resumePlayback: p.resumePlayback, videoFrames: p.videoFrames, tabOrder: p.tabOrder, savedSearches: p.savedSearches, frameSearch: p.frameSearch, rememberVolume: p.rememberVolume, startVolume: p.startVolume, watchedBar: p.watchedBar, panicKeys: p.panicKeys, language: p.language, toasts: p.toasts, defaultSort: p.defaultSort, defaultDir: p.defaultDir, tablePreviewScale: p.tablePreviewScale,
    relatedCount: p.relatedCount, relatedOrder: p.relatedOrder, playlistPlay: p.playlistPlay, queueCollapsed: p.queueCollapsed,
    radarTheme: p.radarTheme, radarSort: p.radarSort, radarHover: p.radarHover, radarPlayOnOpen: p.radarPlayOnOpen,
    radarView: p.radarView, schedulerView: p.schedulerView, sidebarCompact: p.sidebarCompact,
    filtersBg: p.filtersBg, filtersBgColor: p.filtersBgColor,
    postersSize: p.postersSize, postersShape: p.postersShape, postersTitles: p.postersTitles, postersPreview: p.postersPreview,
    postersPreviewDelay: p.postersPreviewDelay, postersEnter: p.postersEnter, postersOrder: p.postersOrder, postersMax: p.postersMax,
    postersSpeed: p.postersSpeed, postersHideUi: p.postersHideUi,
    videoFaces: p.videoFaces, videoFacesPageSize: p.videoFacesPageSize, sharedScenes: p.sharedScenes, facesPageSize: p.facesPageSize,
    facesPictureSize: p.facesPictureSize, facesMinScore: p.facesMinScore, facesSort: p.facesSort, facesDesc: p.facesDesc, wallPick: p.wallPick, wallPickAnimate: p.wallPickAnimate, wallPickSeconds: p.wallPickSeconds, wallZoomStep: p.wallZoomStep, wallZoomStart: p.wallZoomStart, wallStartView: p.wallStartView, wallAllow2d: p.wallAllow2d, wallStartWith: p.wallStartWith, wallTagCommon: p.wallTagCommon, wallTagMin: p.wallTagMin, wallPanel: p.wallPanel, wallMinShared: p.wallMinShared, wallWithCo: p.wallWithCo, wallMaxVideos: p.wallMaxVideos, wallTurnSpeed: p.wallTurnSpeed, wallMovePct: p.wallMovePct, wallArrows: p.wallArrows, wallDblClick: p.wallDblClick, wallHoverGrow: p.wallHoverGrow, wallHoverTitle: p.wallHoverTitle, wallDetails: p.wallDetails, wallGlide: p.wallGlide, wallKeySpeed: p.wallKeySpeed, wallPictureSize: p.wallPictureSize, wallDetail: p.wallDetail, wallLines: p.wallLines, wallTitles: p.wallTitles, wallBackground: p.wallBackground, wallHover: p.wallHover, wallHoverDelay: p.wallHoverDelay, wallHoverSize: p.wallHoverSize, relatedBadges: p.relatedBadges, chipColorsOn: p.chipColorsOn, chipColors: p.chipColors,
    customTheme: p.customTheme,
  });
}

async function loadPrefs() {
  try {
    const s = (await api("/api/me/settings")) || {};
    if (THEMES.includes(s.theme)) session.prefs.theme = s.theme;
    if (s.ui) Object.assign(session.prefs, normalizeUi(s.ui));
  } catch { /* keep cached/defaults */ }
  applyPrefs();
  cacheLocally();
  await syncLanguage();
}

/** Shows the account's language (or the server default) if another one is showing. */
export async function syncLanguage() {
  const code = await pickLanguage(session.prefs.language);
  if (code !== i18n.code) await setLanguage(code);
}

function cacheLocally() {
  try {
    localStorage.setItem("pmv-theme", session.prefs.theme);
    localStorage.setItem("pmv-ui", JSON.stringify(uiSnapshot()));
  } catch { /* storage unavailable */ }
}

let saveTimer = null;
/** Changes a preference, applies it immediately and saves it to the account. */
export function savePref(key, value) {
  session.prefs[key] = value;
  if (key === "sidebarCollapsed") {
    try { localStorage.setItem("pmv-sidebar", value ? "collapsed" : "expanded"); } catch { /* ignore */ }
    return;
  }
  if (key === "adminFolded") {
    try { localStorage.setItem("pmv-admin-nav", value ? "folded" : "open"); } catch { /* ignore */ }
    return;
  }
  applyPrefs();
  cacheLocally();
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => flushPrefs(), 400);
}

/** Sends pending preference changes now. `keepalive` lets the request finish while the page closes. */
function flushPrefs(keepalive = false) {
  if (saveTimer === null) return;
  clearTimeout(saveTimer);
  saveTimer = null;
  fetch("/api/me/settings", {
    method: "PATCH", credentials: "same-origin", keepalive, headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ settings: { theme: session.prefs.theme, ui: uiSnapshot() } }),
  }).catch(() => { /* not critical: kept locally */ });
}
// Closing or reloading the tab right after a change would otherwise drop it.
window.addEventListener("pagehide", () => flushPrefs(true));

/** After the admin changed roles / groups / someone's access: fetch my current
 *  permissions and update them in place (the page re-checks what it shows). */
export async function refreshPermissions() {
  if (!session.user) return;
  try {
    const status = await api("/api/auth/status");
    if (status?.user) Object.assign(session.user, { role: status.user.role, permissions: status.user.permissions });
  } catch { /* signed out: the next request handles it */ }
}

export async function loadSession() {
  try {
    const status = await api("/api/auth/status");
    if (!status?.user) throw new Error("not signed in");
    session.user = status.user;
    session.setupRequired = false;
    await loadPrefs();
  } catch {
    session.user = null;
    try { session.setupRequired = !!(await api("/api/setup/status")).setup_required; } catch { session.setupRequired = false; }
  }
  session.ready = true;
}

export async function login(username, password) {
  const result = await api("/api/auth/login", { method: "POST", body: { username, password } });
  session.user = result.user;
  await loadPrefs();
}

export async function completeSetup(setupCode, username, password) {
  const result = await api("/api/setup/admin", { method: "POST", body: { setup_code: setupCode, username, password } });
  session.user = result.user;
  session.setupRequired = false;
  await loadPrefs();
}

export async function logout() {
  try { await api("/api/auth/logout", { method: "POST" }); } catch { /* signed out anyway */ }
  session.user = null;
}
