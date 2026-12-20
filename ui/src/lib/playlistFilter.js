// 4.2.0: the playlists you can see, by name -- for the library's "In playlist" filter and its chips.
// Loaded again each time the Filters panel opens (a cheap list), once for a link that names playlists.
import { reactive } from "vue";
import { api } from "./api.js";
import { t } from "./i18n.js";

export const playlistNames = reactive({ list: null });
let loading = null;

export function loadPlaylistNames(force = false) {
  if (!force && (playlistNames.list || loading)) return loading;
  loading = api("/api/playlists/names")
    .then((r) => { playlistNames.list = r.playlists || []; })
    .catch(() => { playlistNames.list = playlistNames.list || []; })
    .finally(() => { loading = null; });
  return loading;
}
export const reloadPlaylistNames = () => loadPlaylistNames(true);

/** How a playlist shows in the filter: its name, with the owner's for someone else's. */
export function playlistLabel(p) {
  if (!p) return "";
  if (p.favorites && p.mine) return t("Favorites");
  return p.mine ? p.name : t("{name} (by {owner})", { name: p.name, owner: p.owner || "?" });
}
export const playlistById = (id) => (playlistNames.list || []).find((p) => p.id === id);
