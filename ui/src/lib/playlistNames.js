// 3.17.0: a user's playlists have different names. When the server answers 409 with
// `existing` (backend/library_mixins/playlists.py), these ask what to do instead.
import { t } from "./i18n.js";
import { askConfirm } from "../stores/confirm.js";

/** The playlist that has the name, from an ApiError, or null. */
export const takenBy = (err) => (err?.status === 409 && err.data?.existing) || null;

/** Making a playlist: "Open it" (true) or pick another name (false). */
export function askOpenExisting(existing) {
  return askConfirm(t("You already have a playlist called “{name}”. Open it?", { name: existing.name }),
    { title: t("That name is taken"), ok: t("Open it"), cancel: t("Pick another name") });
}

/** Adding videos to a new playlist whose name is taken: "add" to the existing one, or "rename".
 *  A smart one can't take videos: only "rename". */
export async function askAddOrRename(existing) {
  if (existing.kind !== "manual") {
    await askConfirm(t("You already have a smart playlist called “{name}” — it's filled by its filter, so videos can't be added to it. Pick another name for the new one.", { name: existing.name }),
      { title: t("That name is taken"), ok: t("Pick another name"), cancel: t("Close") });
    return "rename";
  }
  return (await askConfirm(t("You already have a playlist called “{name}”. Add to it, or make a new playlist with another name?", { name: existing.name }),
    { title: t("That name is taken"), ok: t("Add to “{name}”", { name: existing.name }), cancel: t("Pick another name") })) ? "add" : "rename";
}
