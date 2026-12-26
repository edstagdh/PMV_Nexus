package com.pmvnexus.app.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.bool
import com.pmvnexus.app.jo
import com.pmvnexus.app.obj
import com.pmvnexus.app.objs
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import org.json.JSONObject

val SERVER_TABS = listOf("download" to "Download", "reencode" to "Re-encode", "uploads" to "Uploads", "duplicates" to "Duplicate scan", "work" to "Background work",
    "logging" to "Logging", "proxy" to "Proxy", "performers" to "Performers", "pmvstash" to "PMVStash", "radar" to "Radar", "credentials" to "Credentials", "opening" to "Opening the app")

private val X265_PRESETS = listOf("ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow").map { it to it }
private val AV1_PRESETS = (0..13).map { it.toString() to (if (it == 8) "$it (default)" else if (it <= 3) "$it — very slow" else if (it <= 6) "$it — slow" else "$it") }
private val EMBED_FIELDS = listOf("title" to "Title", "performers" to "Performers", "creators" to "Creators", "date" to "Date", "tags" to "Tags", "music" to "Music",
    "description" to "Description", "link" to "Link")

/** Server Settings (admins): every tab of the web page, as native forms. */
@Composable
fun ServerSettingsScreen(tab: String) {
    val app = LocalApp.current
    val nav = LocalNav.current
    var t by keepState("tab") { tab.ifEmpty { "download" } }
    Screen(
        title = "Server Settings",
        actions = { TextButton(onClick = { nav.go(Route.SetupWizard) }) { Text("Setup wizard") } },
    ) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                SERVER_TABS.forEach { (k, label) -> Chip(label, color = MaterialTheme.colorScheme.primary, selected = t == k) { t = k } }
            }
            if (!app.session.isAdmin) { Empty("Only admins can change the server's settings.", Ic.Lock); return@Column }
            ServerSettingsTab(t)
        }
    }
}

/** One tab's forms (also used by the setup wizard). */
@Composable
fun ServerSettingsTab(t: String) {
    val app = LocalApp.current
    val load = rememberLoad("settings") { app.api.get("/api/settings") }
    val creds = rememberLoad("creds", t == "credentials") { if (t == "credentials") app.api.get("/api/credentials") else JSONObject() }
    LoadView(load) { s ->
        Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 12.dp).padding(bottom = 96.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            val reload = { load.reload(quiet = true) }
            when (t) {
                "download" -> DownloadTab(s, reload)
                "reencode" -> {
                    val enc = s.obj("system")?.obj("encoders")
                    SettingsSection("Re-encode", s.obj("reencode") ?: JSONObject(), "/api/settings/reencode", listOf(
                        F.Choice("codec", "Codec", listOf("hevc" to "HEVC (H.265)", "av1" to "AV1", "h264" to "AVC (H.264)").filter { enc?.optBoolean(it.first, true) != false },
                            hint = "HEVC plays almost everywhere; AV1 is smaller but slower; AVC plays on everything but files get bigger."),
                        F.Bool("ask_each_time", "Ask each time", "The Re-encode dialog lets you change this time's settings."),
                        F.Title("HEVC"), F.Num("target_crf", "Quality (CRF)", "Lower = better and bigger. 24 is a good start.", 0.0, 51.0), F.Choice("preset", "Preset", X265_PRESETS),
                        F.Title("AV1"), F.Num("av1_crf", "Quality (CRF)", "", 1.0, 63.0), F.Choice("av1_preset", "Preset", AV1_PRESETS, number = true),
                        F.Title("AVC"), F.Num("h264_crf", "Quality (CRF)", "", 0.0, 51.0), F.Choice("h264_preset", "Preset", X265_PRESETS),
                        F.Title("Every re-encode"),
                        F.Bool("copy_audio", "Keep the audio as it is"), F.Bool("downscale", "Make it 1080p when bigger"), F.Bool("remove_chapters", "Remove chapters"),
                        F.Bool("keep_original_file", "Keep the original file"), F.Bool("check_first", "Check the file for damage first"), F.Bool("warn_crf", "Warn about a very low CRF"),
                        F.Choice("cpu_limit_mode", "Limit the CPU by", listOf("percent" to "A share of it", "cores" to "Cores")),
                        F.Num("cpu_limit_percent", "CPU share", "", 10.0, 100.0, unit = "%"), F.Num("cpu_limit_cores", "Cores", "", 1.0, 256.0),
                    ), onSaved = reload)
                    SettingsSection("Re-encoding on or off", s.obj("features") ?: JSONObject(), "/api/settings/features", listOf(F.Bool("reencode", "Re-encoding is on", "Off hides it everywhere.")), onSaved = reload)
                    SettingsSection("Converting while watching", s.obj("playback") ?: JSONObject(), "/api/settings/playback", listOf(
                        F.Bool("live_convert", "Convert while watching", "720p button in the player; also for files a browser can't play."),
                        F.Choice("max_height", "Height", listOf("720" to "720p", "480" to "480p"), number = true),
                        F.Num("cpu_percent", "CPU share", "", 10.0, 100.0, unit = "%"), F.Num("max_sessions", "At most at the same time", "", 1.0, 10.0),
                    ), onSaved = reload)
                }
                "uploads" -> SettingsSection("Uploads", s.obj("upload") ?: JSONObject(), "/api/settings/upload", listOf(
                    F.Bool("auto_convert", "Convert without asking", "Files phones and browsers can't play."),
                    F.Choice("convert_codec", "Convert to", listOf("h264" to "AVC (H.264)", "hevc" to "HEVC (H.265)", "av1" to "AV1")),
                    F.Num("h264_crf", "AVC quality (CRF)", "", 0.0, 51.0), F.Choice("h264_preset", "AVC preset", X265_PRESETS),
                    F.Choice("virus_scan", "Virus scan", listOf("auto" to "When a scanner is installed", "on" to "Always (refuse without a scanner)", "off" to "Off")),
                    F.Choice("hash_check", "VirusTotal check", listOf("off" to "Off", "on" to "On (needs its key)")),
                    F.Num("max_size_gb", "Biggest file", "", 1.0, 1000.0, unit = "GB"), F.Num("max_waiting", "Uploads waiting at most", "", 1.0, 100.0),
                    F.Info("scanner", "Scanner found"),
                ), hidden = setOf("scanner", "virustotal_configured"), onSaved = reload)
                "duplicates" -> SettingsSection("Duplicate scan", s.obj("duplicate_scan") ?: JSONObject(), "/api/settings/duplicate-scan", listOf(
                    F.Bool("scan_after_download", "After each download"), F.Bool("scan_after_reencode", "After each re-encode"), F.Bool("scan_after_repair", "After each repair"),
                    F.Choice("algorithm", "How", listOf("grayscale" to "Grayscale (default)", "phash" to "Perceptual hash", "combined" to "Combined")),
                    F.Num("percent", "Alike at least", "", 50.0, 100.0, decimals = true, unit = "%"), F.Num("samples", "Frames compared", "", 3.0, 60.0),
                    F.Num("phash_quorum", "Perceptual hash quorum", "", 0.1, 1.0, decimals = true), F.Num("duration_tolerance_percent", "Lengths may differ by", "", 0.0, 50.0, decimals = true, unit = "%"),
                    F.Bool("use_audio", "Compare the sound too"), F.Num("audio_min_similarity", "Sound alike at least", "", 0.0, 100.0, decimals = true, unit = "%"),
                    F.Num("workers", "Workers", "", 1.0, 16.0),
                    F.Choice("switch_mode", "When a better copy is found", listOf("ask" to "Ask", "auto" to "Switch by itself", "never" to "Never")),
                ), onSaved = reload)
                "work" -> SettingsSection("Background work", s.obj("tasks") ?: JSONObject(), "/api/settings/tasks", listOf(
                    F.Num("cpu_percent", "CPU share for heavy jobs", "", 5.0, 100.0, unit = "%"), F.Num("cpu_slots", "Heavy jobs at the same time", "", 1.0, 16.0),
                    F.Num("disk_slots", "Disk-heavy jobs at the same time", "", 1.0, 16.0), F.Num("memory_limit_mb", "Memory limit (0 = none)", "", 0.0, 65536.0, unit = "MB"),
                    F.Num("unload_idle_minutes", "Leave memory when idle after (0 = never)", "", 0.0, 1440.0, unit = "min"),
                    F.Num("restart_idle_above_mb", "Restart when idle above (0 = never)", "", 0.0, 65536.0, unit = "MB"),
                ), onSaved = reload)
                "logging" -> SettingsSection("Logging", s.obj("logging") ?: JSONObject(), "/api/settings/logging", listOf(
                    F.Bool("enabled", "Logging"), F.Choice("level", "Level", listOf("DEBUG" to "Debug", "INFO" to "Info", "WARNING" to "Warning", "ERROR" to "Error")),
                    F.Bool("console", "In the console"), F.Bool("file", "In files"), F.Bool("app_log", "In the app (Management → Logs)"),
                    F.Text("rotation", "New file every", "e.g. 1 month, 500 MB"), F.Text("retention", "Keep files for", "e.g. 12 months"),
                    F.Num("app_log_retention_days", "Keep the app's log for", "", 1.0, 3650.0, unit = "days"), F.Num("app_log_max_rows", "At most rows", "", 1000.0, 10_000_000.0),
                    F.Choice("ip_mode", "Addresses in the log", listOf("hashed" to "Pseudonym", "masked" to "Last part only", "full" to "Full address", "off" to "Not recorded")),
                    F.Info("log_dir", "Folder"),
                ), hidden = setOf("log_dir"), onSaved = reload)
                "proxy" -> ProxyTab(s, reload)
                "performers" -> SettingsSection("Performers", s.obj("performers") ?: JSONObject(), "/api/settings/performers", listOf(
                    F.Bool("merge_aliases", "Merge aliases", "Different names of the same person show as one."),
                    F.Num("refresh_days", "Read profiles again after", "", 7.0, 365.0, unit = "days"),
                    F.Num("tpdb_timeout", "Wait for the sites", "", 10.0, 600.0, unit = "s"), F.Num("tpdb_retries", "Tries", "", 0.0, 5.0),
                    F.Picks("site_order", "Order of the sites", listOf("tpdb" to "ThePornDB", "stashdb" to "StashDB", "fansdb" to "FansDB", "pmvstash" to "PMVStash"), ordered = true),
                    F.Names("animated_tags", "Animated videos (tags)", "Videos with these tags aren't matched by face.", app.session.summary?.obj("facets").strs("tags")),
                ), hidden = setOf("tpdb_configured"), onSaved = reload)
                "pmvstash" -> {
                    val p = s.obj("pmvstash") ?: JSONObject()
                    SettingsSection("PMVStash's details", p, "/api/settings/pmvstash", listOf(
                        F.Picks("prefer", "Use the matched scene's", listOf("title" to "Title", "description" to "Description", "upload_date" to "Upload date", "creator" to "Creator"),
                            hint = "For videos matched for sure (picked, exact, or marked Looks right)."),
                        F.Title("Sending by hand"),
                        F.Bool("contribute.enabled", "Allow sending to PMVStash", "By an admin, from a video's page: drafts, edits, fingerprints."),
                        F.Bool("contribute.description", "Description in a draft"), F.Bool("contribute.music", "Music list (added to the description)"),
                        F.Bool("contribute.cover", "The cover (the video's thumbnail)"), F.Bool("contribute.link", "The PMVHaven address"), F.Bool("contribute.tags", "The tags"),
                        F.Bool("contribute.unmatched_performers", "Performers PMVStash doesn't know"),
                        F.Bool("contribute.phash", "Fingerprint: perceptual hash"), F.Bool("contribute.oshash", "Fingerprint: OSHash (reads 128 KB)"), F.Bool("contribute.md5", "Fingerprint: MD5 (reads the whole file)"),
                        F.Choice("contribute.open_draft", "After sending a draft or an edit", listOf("tab" to "Open it on PMVStash", "link" to "Only show its link")),
                        F.Title("Fingerprints by themselves"),
                        F.Bool("contribute.auto_fingerprints", "Send fingerprints of sure matches by themselves", "After each matching run: perceptual hash and OSHash, once. No drafts, no edits, no MD5."),
                    ), others = false, onSaved = reload)
                }
                "radar" -> SettingsSection("Radar", s.obj("radar") ?: JSONObject(), "/api/settings/radar", listOf(
                    F.Bool("enabled", "Radar"), F.Num("days", "Days that count as new", "", 1.0, 30.0), F.Num("keep_days", "Keep found videos for", "", 1.0, 90.0, unit = "days"),
                    F.Num("max_pages", "Pages per look (100 uploads each)", "", 1.0, 500.0), F.Bool("other_names", "Other names", "Also the aliases of the performer profile a favourite is linked to."),
                    F.Num("min_minutes", "Shortest video", "", 0.0, 120.0, unit = "min"),
                    F.Choice("in_library", "Videos already in the library", listOf("mark" to "Show them marked", "hide" to "Leave them out")),
                    F.Bool("notify", "Notifications"), F.Choice("start_quality", "Starting quality", listOf("auto" to "Automatic", "highest" to "Highest", "lowest" to "Lowest")),
                    F.Choice("play_via", "Play videos", listOf("auto" to "From PMVHaven, through this server when needed", "direct" to "Always from PMVHaven", "app" to "Always through this server")),
                    F.Bool("save_media", "Keep thumbnails and previews"),
                ), onSaved = reload)
                "credentials" -> CredentialsTab(creds)
                "opening" -> SettingsSection("Opening the app", s.obj("tray") ?: JSONObject(), "/api/settings/tray", listOf(
                    F.Bool("open_browser", "Open the browser when the shortcut starts the app"),
                    F.Text("browser", "Browser (empty = the default)", "Only changeable on the computer the app runs on."),
                ), hidden = setOf("browser_editable"), body = { d -> jo("open_browser" to d.bool("open_browser"), "browser" to if (s.obj("tray").bool("browser_editable")) d.str("browser") else null) }, onSaved = reload)
            }
        }
    }
}

@Composable
private fun DownloadTab(s: JSONObject, reload: () -> Unit) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val d = s.obj("download") ?: JSONObject()
    SettingsSection("Downloads", d, "/api/settings/download", listOf(
        F.Num("max_concurrent_downloads", "Downloads at the same time", "", 1.0, 10.0), F.Num("max_retries", "Tries before failing", "", 1.0, 10.0),
        F.Num("chunk_size_kb", "Chunk size", "", 64.0, 8192.0, unit = "KB"), F.Bool("download_funscripts", "Also the .funscript file"),
        F.Bool("save_metadata_json", "A details file next to every video"), F.Bool("thumbnails_webp", "Thumbnails as WebP"),
        F.Text("naming_pattern", "File names", "Parts: {creator} {creators} {date} {year} {title} {performers} {site} — the title has to be in it."),
        F.Num("min_free_percent", "Keep this much of the drive free", "", 0.0, 50.0, unit = "%"),
    ), hidden = setOf("output_dir", "cache_dir", "performer_photos", "own_photos", "generated", "generated_in_cache", "backups", "performer_photos_dir", "own_photos_dir", "generated_dir"), onSaved = reload)
    Panel("Folders", subtitle = "Moving can take long; the app copies what's there when you ask.") {
        Column {
            FolderRow("Videos", d.str("output_dir")) { dir, move -> entry.task(context, "Done") { app.api.post("/api/settings/download-dir", jo("new_dir" to dir, "move_existing" to move)); reload() } }
            FolderRow("Thumbnails, previews and details", d.str("cache_dir")) { dir, move -> entry.task(context, "Done") { app.api.post("/api/settings/cache-dir", jo("new_dir" to dir, "move_existing" to move)); reload() } }
            listOf("performer_photos" to "Performer photos from the sites", "own_photos" to "Your own performer photos", "generated" to "Generated files", "backups" to "Backups").forEach { (k, label) ->
                val cur = d.opt(k).let { v -> if (v is JSONObject) v.str("path") else v?.toString() ?: "" }
                FolderRow(label, cur) { dir, move -> entry.task(context, "Done") { app.api.post("/api/settings/app-folder", jo("kind" to k, "new_dir" to dir, "move_existing" to move)); reload() } }
            }
        }
    }
    SettingsSection("Details in the video files", s.obj("embed") ?: JSONObject(), "/api/settings/embed", listOf(
        F.Bool("new_videos", "New downloads and uploads get them right away"),
        F.Picks("fields", "Which details", EMBED_FIELDS),
    ), onSaved = reload)
    s.obj("disk")?.let { disk -> Panel("Free space") { disk.keys().forEach { k -> InfoRow(k.replace('_', ' '), disk.opt(k)?.toString() ?: "") } } }
}

@Composable
private fun FolderRow(label: String, value: String, onChange: (String, Boolean) -> Unit) {
    var newDir by remember { mutableStateOf<String?>(null) }
    TextRow(label, value) { if (it.isNotBlank() && it != value) newDir = it.trim() }
    newDir?.let { dir ->
        var move by remember { mutableStateOf(true) }
        ConfirmDialog("Use $dir?", confirm = "Change", onDismiss = { newDir = null }, extra = { SwitchRow("Move what's there now", move) { move = it } }) { onChange(dir, move) }
    }
}

@Composable
private fun ProxyTab(s: JSONObject, reload: () -> Unit) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val p = s.obj("proxy") ?: JSONObject()
    SettingsSection("Proxy", p, "/api/settings/proxy", listOf(
        F.Choice("site_mode", "Use it for the sites", listOf("off" to "Off", "split" to "Some downloads (more at once)", "all" to "Everything")),
        F.Num("proxy_downloads", "Downloads through it", "", 1.0, 10.0), F.Bool("uploads", "Extensions' uploads too"), F.Bool("check_before_use", "Test it before use"),
        F.Text("url", "Address (http://host:port, socks5://…)"), F.Text("username", "Username"), F.Text("password", "Password (empty = keep)", secret = true),
    ), hidden = setOf("password_set"), body = { d -> d.copyWithout("password_set").also { if (it.str("password").isEmpty()) it.remove("password") } }, onSaved = reload)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        GhostButton("Test it") { entry.task(context) { val r = app.api.post("/api/settings/proxy/test"); context.toast(r.str("message").ifEmpty { if (r.bool("ok")) "It works" + (r.str("ip").let { if (it.isNotEmpty()) " ($it)" else "" }) else "It doesn't work" }, long = true) } }
        GhostButton("Status") { entry.task(context) { val r = app.api.get("/api/settings/proxy/status"); context.toast(r.toString().take(300), long = true) } }
    }
}

private fun JSONObject.copyWithout(vararg keys: String): JSONObject = JSONObject(toString()).also { o -> keys.forEach { o.remove(it) } }

@Composable
private fun CredentialsTab(load: LoadState<JSONObject>) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val d = load.data ?: run { Loading(); return }
    d.objs("groups").forEach { g ->
        Panel(g.str("label"), subtitle = g.str("help")) {
            Column {
                g.objs("fields").forEach { f ->
                    val name = f.str("name")
                    val label = f.str("label") + if (f.str("kind") == "secret") (if (f.bool("is_set")) " (set)" else " (not set)") else ""
                    when (f.str("kind")) {
                        "toggle" -> SwitchRow(f.str("label"), f.str("value") == "1") { v -> entry.task(context, "Saved") { app.api.put("/api/credentials", jo("values" to jo(name to if (v) "1" else "0"))); load.reload(true) } }
                        else -> TextRow(label, if (f.str("kind") == "secret") "" else f.str("value"), secret = f.str("kind") == "secret",
                            placeholder = if (f.bool("is_set")) "•••••• (set)" else "") { v ->
                            entry.task(context, "Saved") { app.api.put("/api/credentials", jo("values" to jo(name to v))); load.reload(true) }
                        }
                    }
                    Row {
                        if (f.bool("generate")) TextButton(onClick = { entry.task(context, "Made a new one") { app.api.post("/api/credentials/$name/generate"); load.reload(true) } }) { Text("Make a new one") }
                        if (f.bool("revealable") && f.bool("is_set")) TextButton(onClick = { entry.task(context) { context.toast(app.api.get("/api/credentials/$name/reveal").str("value"), long = true) } }) { Text("Show") }
                        if (f.bool("is_set") && f.str("kind") == "secret") TextButton(onClick = { entry.task(context, "Removed") { app.api.put("/api/credentials", jo("values" to jo(name to ""))); load.reload(true) } }) { Text("Remove") }
                    }
                }
                if (g.str("key") == "pmvhaven") TextButton(onClick = { entry.task(context) { val r = app.api.post("/api/credentials/test/pmvhaven-api", jo()); context.toast(r.str("message").ifEmpty { if (r.bool("ok")) "It works" else "It doesn't work" }, long = true) } }) { Text("Test the PMVHaven key") }
            }
        }
    }
}

/**
 * The setup wizard (a new library): the settings that matter at the start, a step at a time
 * (GET/POST /api/setup-wizard keeps where you are).
 */
@Composable
fun SetupWizardScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val steps = listOf("welcome" to "Welcome", "keys" to "Site keys and accounts", "downloads" to "Downloads and playback", "people" to "Performers, Radar and PMVStash", "upkeep" to "Upkeep", "done" to "Done")
    var step by keepState("step") { 0 }
    var sub by keepState("sub") { "" }
    fun record(state: String) = entry.task(context) { runCatching { app.api.post("/api/setup-wizard", jo("status" to state, "step" to steps[step].first)) } }
    val tabsFor = mapOf("keys" to listOf("credentials"), "downloads" to listOf("download", "reencode"), "people" to listOf("performers", "radar", "pmvstash"), "upkeep" to listOf("work", "duplicates", "logging"))
    Screen(title = "Setup wizard", subtitle = "Step ${step + 1} of ${steps.size}: ${steps[step].second}") { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            val key = steps[step].first
            when (key) {
                "welcome" -> Column(Modifier.padding(16.dp)) {
                    Text("Let's set up PMV Nexus", style = MaterialTheme.typography.headlineSmall)
                    Hint("The settings that matter at the start, a step at a time. Everything here is also in Server Settings.")
                }
                "done" -> Column(Modifier.padding(16.dp)) {
                    Text("That's it", style = MaterialTheme.typography.headlineSmall)
                    Hint("Add videos with Add videos (a link) or Upload. Everything set here can be changed any time in Server Settings, and this wizard is there too.")
                    Hint("Also worth a look: Management → Users, Backups and Scheduler; My Settings for your own look and player.")
                }
                else -> {
                    val tabs = tabsFor[key].orEmpty()
                    val current = sub.takeIf { it in tabs } ?: tabs.first()
                    Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        tabs.forEach { k -> Chip(SERVER_TABS.first { it.first == k }.second, color = MaterialTheme.colorScheme.primary, selected = current == k) { sub = k } }
                    }
                    Column(Modifier.weight(1f)) { ServerSettingsTab(current) }
                }
            }
            if (key == "welcome" || key == "done") Column(Modifier.weight(1f)) {}
            Row(Modifier.padding(12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (step > 0) GhostButton("Back") { step--; sub = "" }
                if (step < steps.lastIndex) PrimaryButton(if (step == 0) "Start" else "Next") { step++; sub = ""; record("open") }
                else PrimaryButton("Finish") { record("done"); context.toast("All set — change any of it later in Server Settings"); nav.back() }
                if (step < steps.lastIndex) TextButton(onClick = { record("skipped"); nav.back() }) { Text("Skip for now") }
            }
        }
    }
}
