import { t, N_ } from "./i18n.js";
// Library view state (the URL: ?q=…&tag=…&dmin=…) <-> GET /api/library
// parameters. Used by the library page, and by playlists: "add everything in
// this view" sends the parameters, a smart playlist stores them, and "open
// in library" turns them back into a library URL.

// 4.0.0: shared by the library page and the poster wall (the same URL keys, the same filters)
const arr = (v) => (v == null ? [] : Array.isArray(v) ? v : [v]);
const num = (v) => (v === undefined || v === null || v === "" || !Number.isFinite(Number(v)) ? null : Number(v));

/** The library page's URL query -> its state (filters, sort, page). `prefs`: My Settings (default sort). */
export function libraryState(q, prefs, visitSeed) {
  return {
    q: q.q || "",
    tags: arr(q.tag), performers: arr(q.performer), creators: arr(q.creator), codecs: arr(q.codec),
    // gone: "1" only videos removed from PMVHaven 💀, "0" only ones still there.
    all: q.match === "all", gone: q.gone === "1" ? true : q.gone === "0" ? false : null,
    stash: q.stash === "1" ? true : q.stash === "0" ? false : null,   // 3.17.10: matched with PMVStash
    // Duration in seconds (3.5.0: ?dsmin / ?dsmax); older links' ?dmin / ?dmax are minutes.
    dsmin: num(q.dsmin) ?? (num(q.dmin) != null ? num(q.dmin) * 60 : null),
    dsmax: num(q.dsmax) ?? (num(q.dmax) != null ? num(q.dmax) * 60 : null),
    rating: num(q.rating),
    // 3.5.0: exclude ("tag:avc title:downbad pov"), only videos without music / performers
    x: q.x || "", nomusic: q.nomusic === "1", noperf: q.noperf === "1",
    // quality: exact quality buckets (any of them); qmin: that quality or better.
    quality: arr(q.quality), qmin: q.qmin || null,
    orient: ["landscape", "portrait", "square"].includes(q.orient) ? q.orient : null,
    // Performer details (2.19.0): cup sizes, hair, eyes, age range, enhanced ("1"/"0").
    pcup: arr(q.pcup), phair: arr(q.phair), peyes: arr(q.peyes), pamin: num(q.pamin), pamax: num(q.pamax),
    penh: q.penh === "1" ? true : q.penh === "0" ? false : null,
    pl: arr(q.pl),   // 4.2.0: in any of these playlists (ids)
    // Without an explicit sort in the URL the user's default (Settings) applies.
    // "created_at" (Date added) was merged into Date acquired in 2.4.0; old links still work.
    sort: (q.sort === "created_at" ? "download_datetime" : q.sort) || prefs.defaultSort,
    dir: q.dir === "asc" || q.dir === "desc" ? q.dir : q.sort ? "desc" : prefs.defaultDir,
    seed: Number.isInteger(Number(q.seed)) && q.seed !== "" && q.seed != null ? Number(q.seed) : visitSeed,
    page: Math.max(1, num(q.page) || 1),
  };
}

/** How many filters are on (the Filters button's count). */
export function filterCount(s) {
  return s.tags.length + s.performers.length + s.creators.length + s.codecs.length
    + (s.dsmin != null || s.dsmax != null) + (s.rating != null) + (s.gone !== null) + (s.stash !== null) + !!s.x.trim() + s.nomusic + s.noperf
    + s.quality.length + (s.qmin !== null) + (s.orient !== null)
    + s.pcup.length + s.phair.length + s.peyes.length + (s.pamin != null || s.pamax != null) + (s.penh !== null)
    + (s.pl?.length || 0);
}

/** Library state (see LibraryView) -> API filter/sort parameters (no paging). */
export function toApiParams(s) {
  const out = {
    search: s.q, tags: s.tags, performers: s.performers, creators: s.creators, codecs: s.codecs,
    match_all: s.all || undefined, gone: s.gone ?? undefined, stash: s.stash ?? undefined,   // stash: 3.17.10
    min_duration: s.dsmin ?? undefined, max_duration: s.dsmax ?? undefined,
    exclude: s.x?.trim() || undefined, no_music: s.nomusic || undefined, no_performers: s.noperf || undefined,  // 3.5.0
    min_rating: s.rating ?? undefined, qualities: s.quality, min_quality: s.qmin ?? undefined, orientation: s.orient ?? undefined,
    // performer details (2.19.0): one of the video's performers has them all
    p_cups: s.pcup, p_hair: s.phair, p_eyes: s.peyes, p_age_min: s.pamin ?? undefined, p_age_max: s.pamax ?? undefined,
    p_enhanced: s.penh ?? undefined,
    playlists: s.pl,
    sort_key: s.sort, sort_dir: s.sort === "random" ? undefined : s.dir,
    sort_seed: s.sort === "random" ? s.seed : undefined,  // Random (3.4.1): the same seed, the same order
  };
  for (const [k, v] of Object.entries(out)) {
    if (v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length)) delete out[k];
  }
  return out;
}

/** API parameters (e.g. a smart playlist's filter) -> library URL query. */
export function toLibraryQuery(p = {}) {
  const q = {};
  if (p.search) q.q = p.search;
  if (p.tags?.length) q.tag = p.tags;
  if (p.performers?.length) q.performer = p.performers;
  if (p.creators?.length) q.creator = p.creators;
  if (p.codecs?.length) q.codec = p.codecs;
  if (p.match_all) q.match = "all";
  if (p.gone === true) q.gone = "1";
  if (p.gone === false) q.gone = "0";
  if (p.stash === true) q.stash = "1";
  if (p.stash === false) q.stash = "0";
  if (p.min_duration != null) q.dsmin = String(Math.round(p.min_duration));
  if (p.max_duration != null) q.dsmax = String(Math.round(p.max_duration));
  if (p.exclude) q.x = p.exclude;
  if (p.no_music) q.nomusic = "1";
  if (p.no_performers) q.noperf = "1";
  if (p.min_rating != null) q.rating = String(p.min_rating);
  if (p.qualities?.length) q.quality = p.qualities;
  if (p.min_quality) q.qmin = p.min_quality;
  if (p.orientation) q.orient = p.orientation;
  if (p.p_cups?.length) q.pcup = p.p_cups;
  if (p.p_hair?.length) q.phair = p.p_hair;
  if (p.p_eyes?.length) q.peyes = p.p_eyes;
  if (p.p_age_min != null) q.pamin = String(p.p_age_min);
  if (p.p_age_max != null) q.pamax = String(p.p_age_max);
  if (p.p_enhanced != null) q.penh = p.p_enhanced ? "1" : "0";
  if (p.playlists?.length) q.pl = p.playlists;
  if (p.sort_key) q.sort = p.sort_key;
  if (p.sort_dir) q.dir = p.sort_dir;
  if (p.sort_seed != null) q.seed = String(p.sort_seed);
  return q;
}

// Words for describeQuery(), marked N_ and translated when used (made before a language loads; 3.7.0).
const SORT_LABELS = {
  download_datetime: N_("date acquired"), upload_date: N_("upload date"), created_at: N_("date acquired"), title: N_("title"),
  creator: N_("creator"), ratings: N_("rating"), views: N_("views"), tech_duration: N_("duration"), tech_filesize: N_("file size"),
  tech_resolution: N_("resolution"), random: N_("random order"), fav_performers: N_("favourite performers"),
};

/** A new order for sort "random" (the URL's ?seed=). */
export const newSeed = () => Math.floor(Math.random() * 2 ** 31);

/** "performer Aurora Vale · tag pmv · 10+ min · sorted by rating" */
export function describeQuery(p = {}) {
  const parts = [];
  if (p.search) parts.push(`“${p.search}”`);
  const lists = { performers: [N_("performer: {values}"), N_("performers: {values}")], tags: [N_("tag: {values}"), N_("tags: {values}")],
    creators: [N_("creator: {values}"), N_("creators: {values}")], codecs: [N_("codec: {values}"), N_("codecs: {values}")],
    qualities: [N_("quality: {values}"), N_("qualities: {values}")] };
  for (const [key, [one, many]] of Object.entries(lists)) {
    if (p[key]?.length) parts.push(t(p[key].length > 1 ? many : one, { values: p[key].join(p.match_all ? " + " : " / ") }));
  }
  if (p.min_quality) parts.push(`${p.min_quality}+`);
  if (p.orientation) parts.push(p.orientation);
  if (p.min_duration != null || p.max_duration != null) {
    const a = p.min_duration != null ? Math.round(p.min_duration / 60) : null;
    const b = p.max_duration != null ? Math.round(p.max_duration / 60) : null;
    parts.push(a != null && b != null ? t("{from}–{to} min", { from: a, to: b }) : a != null ? t("{from}+ min", { from: a }) : t("up to {to} min", { to: b }));
  }
  if (p.exclude) parts.push(t("not {words}", { words: p.exclude }));
  if (p.no_music) parts.push(t("no music"));
  if (p.no_performers) parts.push(t("no performers"));
  if (p.min_rating != null) parts.push(t("rating {percent}%+", { percent: p.min_rating }));
  const who = [];
  if (p.p_cups?.length) who.push(t("cup {cups}", { cups: p.p_cups.join("/") }));
  if (p.p_age_min != null || p.p_age_max != null) who.push(t("age {from}–{to}", { from: p.p_age_min ?? "", to: p.p_age_max ?? "" }));
  if (p.p_hair?.length) who.push(t("{colours} hair", { colours: p.p_hair.join("/") }));
  if (p.p_eyes?.length) who.push(t("{colours} eyes", { colours: p.p_eyes.join("/") }));
  if (p.p_enhanced != null) who.push(p.p_enhanced ? t("enhanced") : t("natural"));
  if (who.length) parts.push(t("a performer with {details}", { details: who.join(", ") }));
  if (p.playlists?.length) parts.push(p.playlists.length > 1 ? t("in one of {n} playlists", { n: p.playlists.length }) : t("in a playlist"));
  if (p.gone === true) parts.push(t("💀 gone from the site"));
  if (p.gone === false) parts.push(t("still on the site"));
  if (p.stash === true) parts.push(t("matched on PMVStash"));
  if (p.stash === false) parts.push(t("not matched on PMVStash"));
  if (p.sort_key) {
    const by = t(SORT_LABELS[p.sort_key] || p.sort_key);
    parts.push(p.sort_dir === "asc" ? t("sorted by {field} (ascending)", { field: by }) : t("sorted by {field}", { field: by }));
  }
  return parts.join(" · ") || t("every video");
}
