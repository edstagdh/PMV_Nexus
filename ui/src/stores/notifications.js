// Notifications (backend/notifications.py): finished / failed downloads,
// re-encodes, repairs, uploads, extensions and jobs, low disk space... New ones
// arrive through the live stream ("notifications" change), pop up as toasts
// (if Settings -> Notifications allows that group) and stay in the
// notification center (components/NotificationBell.vue).
import { reactive } from "vue";
import { api } from "../lib/api.js";
import { toast } from "./toast.js";
import { tn } from "../lib/i18n.js";
import { session } from "./session.js";
import { onLibraryChange } from "./live.js";

export const notes = reactive({ items: [], unread: 0, lastId: 0, loaded: false });

// Category -> the Settings switch that controls its toasts.
const GROUP = { download: "download", reencode: "reencode", repair: "reencode", upload: "upload", extension: "job", job: "job", duplicate: "duplicate", radar: "radar", system: null };
const TYPE = { success: "success", info: "info", warning: "warning", error: "error" };
const MAX_TOASTS_AT_ONCE = 3;

function wantsToast(n) {
  const group = GROUP[n.category];
  if (group === null || group === undefined) return true; // disk space and other system notices always show
  return session.prefs.toasts?.[group] !== false;
}

export async function loadNotifications() {
  try {
    const r = await api("/api/notifications?limit=100");
    notes.items = r.items;
    notes.unread = r.unread;
    notes.lastId = r.last_id;
    notes.loaded = true;
  } catch { /* signed out or offline: try again on the next change */ }
}

// 3.17.3: after any change the list is loaded again (newest 100 + every unread problem), so it
// always matches the badge -- also when another tab or another admin read, deleted or cleared some
// (they used to stay in this list, and a busy day pushed unread problems out of it).
async function fetchNew() {
  if (!notes.loaded) return loadNotifications();
  let r;
  try { r = await api(`/api/notifications?after=${notes.lastId}&limit=50`); } catch { return; }
  notes.unread = r.unread;
  await loadNotifications();
  if (!r.items.length) return;
  const fresh = r.items.filter(wantsToast).reverse(); // oldest first
  if (fresh.length > MAX_TOASTS_AT_ONCE) {
    const bad = fresh.filter((n) => n.level === "error").length;
    toast(bad ? tn("{n} update ({failed} failed) — see the notifications", "{n} updates ({failed} failed) — see the notifications", fresh.length, { failed: bad })
      : tn("{n} update — see the notifications", "{n} updates — see the notifications", fresh.length), { type: bad ? "error" : "info", timeout: 6000 });
  } else {
    for (const n of fresh) {
      toast(n.title, { type: TYPE[n.level] || "info", body: n.body, link: n.link, timeout: n.level === "error" || n.level === "warning" ? 8000 : 5000 });
    }
  }
}

let stop = null;
export function startNotifications() {
  if (stop) return;
  loadNotifications();
  stop = onLibraryChange((changed) => { if (!changed || changed.includes("notifications")) fetchNew(); });
}
export function stopNotifications() {
  stop?.();
  stop = null;
  Object.assign(notes, { items: [], unread: 0, lastId: 0, loaded: false });
}

export async function markAllRead() {
  const r = await api("/api/notifications/read", { method: "POST", body: {} });
  notes.unread = r.unread;
  notes.items = notes.items.map((n) => ({ ...n, read: true }));
}
export async function markRead(ids) {
  const r = await api("/api/notifications/read", { method: "POST", body: { ids } });
  notes.unread = r.unread;
  notes.items = notes.items.map((n) => (ids.includes(n.id) ? { ...n, read: true } : n));
}
export async function deleteNotification(id) {
  const r = await api(`/api/notifications/${id}`, { method: "DELETE" });
  notes.items = notes.items.filter((n) => n.id !== id);
  if (r && typeof r.unread === "number") notes.unread = r.unread;
}
export async function clearNotifications() {
  await api("/api/notifications", { method: "DELETE" });
  notes.items = [];
  notes.unread = 0;
}
