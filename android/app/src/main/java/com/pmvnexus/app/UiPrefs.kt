package com.pmvnexus.app

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONArray
import org.json.JSONObject

/**
 * 4.4.0: what you set in the app. Two kinds:
 *  - DevicePrefs: this device only (look, layout, player) -- a phone and a TV want different things;
 *  - SharedUi: the generic ones kept on your account (/api/me/settings "ui", the same object the web
 *    pages use): default sort, related videos, resume, chip colours, the Radar's sort, saved searches...
 *    Only those keys are changed; everything else the web keeps there is left as it is.
 * Reading a value in a composable makes it redraw when the value changes (tick).
 */
class DevicePrefs(context: Context) {
    private val sp = context.getSharedPreferences("pmv_nexus_ui", Context.MODE_PRIVATE)
    private var o: JSONObject = runCatching { JSONObject(sp.getString("ui", "{}") ?: "{}") }.getOrDefault(JSONObject())
    private val tick = mutableIntStateOf(0)

    private fun read(): JSONObject { tick.intValue; return o }
    private fun write(key: String, value: Any?) {
        o = o.copy().put(key, toJson(value))
        sp.edit().putString("ui", o.toString()).apply()
        tick.intValue++
    }
    fun reset() {
        o = JSONObject()
        sp.edit().putString("ui", "{}").apply()
        tick.intValue++
    }

    private fun s(key: String, def: String, allowed: Collection<String>? = null): String =
        read().str(key, def).let { if (allowed == null || it in allowed) it else def }
    private fun i(key: String, def: Int, min: Int, max: Int): Int = read().int(key, def).coerceIn(min, max)
    private fun b(key: String, def: Boolean): Boolean = read().bool(key, def)
    private fun list(key: String, def: List<String>): List<String> = if (read().has(key)) read().strs(key) else def

    // ---- look
    var theme: String get() = s("theme", "dark", THEMES); set(v) = write("theme", v)
    var accent: String get() = s("accent", "#F97316").takeIf { HEX.matches(it) } ?: "#F97316"; set(v) = write("accent", v)
    var textScale: Int get() = i("textScale", 100, 80, 140); set(v) = write("textScale", v)
    var columns: Int get() = i("columns", 0, 0, 8); set(v) = write("columns", v)
    var cardSize: String get() = s("cardSize", "m", listOf("s", "m", "l")); set(v) = write("cardSize", v)
    var cardShows: List<String> get() = list("cardShows", CARD_DEFAULT); set(v) = write("cardShows", v)
    var libraryView: String get() = s("libraryView", "grid", listOf("grid", "list")); set(v) = write("libraryView", v)
    var roundCorners: Int get() = i("roundCorners", 12, 0, 24); set(v) = write("roundCorners", v)
    var previewOnPress: Boolean get() = b("previewOnPress", true); set(v) = write("previewOnPress", v)
    var performerGrid: String get() = s("performerGrid", "m", listOf("s", "m", "l")); set(v) = write("performerGrid", v)

    // ---- layout
    var bottomBar: Boolean get() = b("bottomBar", true); set(v) = write("bottomBar", v)
    /** Up to 5 places in the bottom bar, in order. */
    var barItems: List<String> get() = list("barItems", BAR_DEFAULT).take(5); set(v) = write("barItems", v.take(5))
    /** The menu's order (places not listed come after, in the app's order). */
    var menuOrder: List<String> get() = list("menuOrder", emptyList()); set(v) = write("menuOrder", v)
    var menuHidden: List<String> get() = list("menuHidden", emptyList()); set(v) = write("menuHidden", v)
    var startScreen: String get() = s("startScreen", "library"); set(v) = write("startScreen", v)
    var librarySort: String get() = s("librarySort", ""); set(v) = write("librarySort", v)          // "" = the account's default
    var libraryDir: String get() = s("libraryDir", ""); set(v) = write("libraryDir", v)
    var pageSize: Int get() = i("pageSize", 60, 30, 200); set(v) = write("pageSize", v)
    var confirmRemove: Boolean get() = b("confirmRemove", true); set(v) = write("confirmRemove", v)

    // ---- player
    var gestures: Boolean get() = b("gestures", true); set(v) = write("gestures", v)
    var brightnessSide: String get() = s("brightnessSide", "left", listOf("left", "right")); set(v) = write("brightnessSide", v)
    var doubleTapSeek: Int get() = i("doubleTapSeek", 10, 0, 60); set(v) = write("doubleTapSeek", v)
    var seekStep: Int get() = i("seekStep", 10, 5, 60); set(v) = write("seekStep", v)
    var autoplayNext: Boolean get() = b("autoplayNext", false); set(v) = write("autoplayNext", v)
    var speed: Float get() = read().dbl("speed", 1.0).toFloat().coerceIn(0.25f, 3f); set(v) = write("speed", v.toDouble())
    var orientation: String get() = s("orientation", "video", listOf("video", "landscape", "sensor", "keep")); set(v) = write("orientation", v)
    var quality: String get() = s("quality", "original", listOf("original", "720", "480")); set(v) = write("quality", v)
    var pip: Boolean get() = b("pip", true); set(v) = write("pip", v)
    var startMuted: Boolean get() = b("startMuted", false); set(v) = write("startMuted", v)
    var loop: Boolean get() = b("loop", false); set(v) = write("loop", v)
    var controllerTimeout: Int get() = i("controllerTimeout", 3, 1, 15); set(v) = write("controllerTimeout", v)
    // 4.6.0
    var faceDownPause: Boolean get() = b("faceDownPause", true); set(v) = write("faceDownPause", v)
    /** "Are you still there?" after this many minutes playing without a touch (0 = never). */
    var stillThereMinutes: Int get() = i("stillThereMinutes", 90, 0, 600); set(v) = write("stillThereMinutes", v)
    var keepScreenOn: Boolean get() = b("keepScreenOn", true); set(v) = write("keepScreenOn", v)
    /** The Mosaic: a tap plays the poster's preview, a second tap opens it ("preview"), or a tap opens it ("open"). */
    var mosaicTap: String get() = s("mosaicTap", "preview", listOf("preview", "open")); set(v) = write("mosaicTap", v)
    var mosaicSound: Boolean get() = b("mosaicSound", false); set(v) = write("mosaicSound", v)
    /** The video page's minimise gesture (swipe the player down: mini-player; up: full screen). */
    var swipeToMini: Boolean get() = b("swipeToMini", true); set(v) = write("swipeToMini", v)

    // ---- 4.5.0: updates of the app (GitHub releases)
    var updateCheck: String get() = s("updateCheck", "daily", listOf("open", "daily", "weekly", "never")); set(v) = write("updateCheck", v)
    /** "newest" release, or the one matching the "server"'s version. */
    var updateTarget: String get() = s("updateTarget", "newest", listOf("newest", "server")); set(v) = write("updateTarget", v)
    var autoDownload: Boolean get() = b("autoDownload", false); set(v) = write("autoDownload", v)
    /** 4.6.0: "both" = your server's APK, else GitHub's; "server" = your server only (no internet); "github". */
    var updateSource: String get() = s("updateSource", "both", listOf("both", "server", "github")); set(v) = write("updateSource", v)
    var lastUpdateCheck: Long get() = read().optLong("lastUpdateCheck", 0L); set(v) = write("lastUpdateCheck", v)
    var skippedVersion: String get() = s("skippedVersion", ""); set(v) = write("skippedVersion", v)
    var updateToldFor: String get() = s("updateToldFor", ""); set(v) = write("updateToldFor", v)

    // ---- 4.5.0: the device's own playlist of what's saved on it (ids in your order; new ones at the end)
    var offlineOrder: List<String> get() = list("offlineOrder", emptyList()); set(v) = write("offlineOrder", v)
    var offlineLoop: Boolean get() = b("offlineLoop", false); set(v) = write("offlineLoop", v)

    companion object {
        val THEMES = listOf("dark", "amoled", "light", "system")
        val HEX = Regex("^#[0-9A-Fa-f]{6}$")
        val ACCENTS = listOf("#F97316", "#EF4444", "#EC4899", "#A855F7", "#6366F1", "#3B82F6", "#06B6D4", "#14B8A6", "#22C55E", "#84CC16", "#EAB308")
        /** What a video's card shows. */
        val CARD_PARTS = listOf("creator", "performers", "duration", "quality", "watched", "rating", "views", "added", "size", "codec")
        val CARD_DEFAULT = listOf("creator", "performers", "duration", "quality", "watched")
        val BAR_DEFAULT = listOf("library", "performers", "radar", "playlists", "more")
    }
}

/** The account's generic preferences (shared with the web pages). */
class SharedUi(private val api: Api) {
    var ui by mutableStateOf(JSONObject())
        private set
    var loaded by mutableStateOf(false)
        private set

    suspend fun load() {
        runCatching {
            val s = api.get("/api/me/settings")
            ui = s.obj("ui") ?: JSONObject()
            loaded = true
        }
    }

    /** Changes one of the shared keys and saves the account's ui object (other keys kept as they are). */
    suspend fun set(key: String, value: Any?) {
        require(key in SHARED) { "not a shared setting: $key" }
        val next = ui.copy().put(key, toJson(value))
        ui = next
        runCatching { api.patch("/api/me/settings", jo("settings" to jo("ui" to next))) }
    }

    // readers with the web's defaults (ui/src/stores/session.js DEFAULT_UI)
    val defaultSort: String get() = ui.str("defaultSort", "download_datetime")
    val defaultDir: String get() = ui.str("defaultDir", "desc").let { if (it == "asc") "asc" else "desc" }
    val relatedCount: Int get() = ui.int("relatedCount", 15).coerceIn(0, 40)
    val relatedOrder: String get() = if (ui.str("relatedOrder") == "random") "random" else "best"
    val resumePlayback: Boolean get() = ui.bool("resumePlayback", true)
    val watchedBar: Boolean get() = ui.bool("watchedBar", true)
    val chipColorsOn: Boolean get() = ui.bool("chipColorsOn", true)
    val radarSort: String get() = ui.str("radarSort", "newest")
    val playlistPlay: String get() = if (ui.str("playlistPlay") == "shuffle") "shuffle" else "order"
    fun chipColor(kind: String): String {
        val c = ui.obj("chipColors").str(kind)
        return if (DevicePrefs.HEX.matches(c)) c else CHIP_DEFAULTS[kind] ?: "#94A3B8"
    }
    /** [{name, query: {key: text | [texts]}}] -- the library's saved searches. */
    val savedSearches: List<JSONObject> get() = ui.objs("savedSearches")
    fun toast(group: String): Boolean = ui.obj("toasts").bool(group, true)

    companion object {
        val SHARED = setOf("defaultSort", "defaultDir", "relatedCount", "relatedOrder", "resumePlayback", "watchedBar",
            "chipColorsOn", "chipColors", "radarSort", "radarTheme", "playlistPlay", "savedSearches", "toasts", "language")
        val CHIP_DEFAULTS = mapOf("female" to "#EC4899", "male" to "#38BDF8", "trans" to "#C084FC", "unknown" to "#94A3B8",
            "tag" to "#EAB308", "music" to "#22C55E", "creator" to "#F97316")
    }
}

/** A JSONArray of texts as a mutable list (for editing). */
fun JSONArray.toStringList(): MutableList<String> = strs().toMutableList()
