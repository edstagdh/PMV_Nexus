package com.pmvnexus.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.Saved
import com.pmvnexus.app.SavedState
import com.pmvnexus.app.int
import com.pmvnexus.app.jo
import com.pmvnexus.app.num
import com.pmvnexus.app.objs
import com.pmvnexus.app.str
import kotlinx.coroutines.delay
import java.io.File

/** A link the server gave (a notification's "/video/<id>", "/radar"...) -> the app's page. */
fun routeForLink(link: String): Route? {
    val path = link.substringBefore("?").substringBefore("#")
    val parts = path.trim('/').split("/").filter { it.isNotEmpty() }.map { java.net.URLDecoder.decode(it, "UTF-8") }
    return when (parts.firstOrNull()) {
        null -> Route.Library()
        "video" -> parts.getOrNull(1)?.let { Route.Video(it) }
        "performer" -> parts.getOrNull(1)?.let { Route.Performer(it) }
        "performers" -> Route.Performers
        "playlist" -> parts.getOrNull(1)?.let { Route.Playlist(it) }
        "playlists" -> Route.Playlists
        "radar" -> Route.Radar
        "tasks" -> Route.Tasks
        "playing" -> Route.Playing
        "upload" -> Route.Upload
        "settings" -> Route.MySettings
        "help" -> Route.Help(parts.getOrNull(1) ?: "guide")
        "mosaic", "posters" -> Route.Mosaic
        "connections", "wall" -> Route.Connections
        "admin" -> when (parts.getOrNull(1)) {
            "server" -> Route.ServerSettings()
            "setup" -> Route.SetupWizard
            "portal" -> parts.getOrNull(2)?.let { Route.Admin(it) } ?: Route.Management
            null -> Route.ServerSettings()
            else -> Route.Admin(parts[1])
        }
        else -> null
    }
}

@Composable
fun PlayingScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val load = rememberLoad("playing") { app.api.get("/api/now-playing") }
    LaunchedEffect(Unit) { while (true) { delay(10_000); load.reload(quiet = true) } }
    OnLive(match = { c -> c == null || "playing" in c }) { load.reload(quiet = true) }
    Screen(title = "Currently Playing", subtitle = "What's being watched right now") { pad ->
        LoadView(load, Modifier.padding(pad)) { d ->
            val items = d.objs("items")
            val radar = d.objs("radar")   // 4.5.0: Radar videos being played
            if (items.isEmpty() && radar.isEmpty()) Empty("Nothing is playing right now.", Ic.Play)
            LazyVerticalGrid(videoColumns(app.ui, false), contentPadding = ListPadding, horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                items(items, key = { it.str("id") }) { v -> VideoCard(v) { nav.go(Route.Video(v.str("id"))) } }
                items(radar, key = { "radar:" + it.str("id") }) { r ->
                    Column(Modifier.clip(MaterialTheme.shapes.medium).clickable { nav.go(Route.Radar) }) {
                        Box(Modifier.fillMaxWidth().aspectRatio(16f / 9f).clip(MaterialTheme.shapes.medium)) {
                            Thumb(r.str("thumbnail").ifEmpty { null }?.let { app.api.abs(it) }, Modifier.fillMaxSize())
                            Badge("Radar", Modifier.align(Alignment.TopStart).padding(4.dp))
                        }
                        Text(r.str("title").ifEmpty { r.str("id") }, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 4.dp))
                        Hint(r.str("uploader"))
                    }
                }
            }
        }
    }
}

/** 4.5.0: what's saved on this device in your order (the device's playlist): your order first, newer ones after. */
fun deviceOrder(app: com.pmvnexus.app.NexusApp): List<Saved> {
    val list = app.downloads.items.toList()
    val byId = list.associateBy { it.video.id }
    val order = app.ui.offlineOrder.mapNotNull { byId[it] }
    return order + list.filter { it !in order }
}

/** Videos saved on this device (watch without a connection); 4.5.0: they're also the device's own playlist. */
@Composable
fun DownloadsScreen(offline: Boolean, onSignIn: () -> Unit, onRetry: () -> Unit) {
    val app = LocalApp.current
    val nav = LocalNav.current
    val context = LocalContext.current
    var tick by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) { while (true) { delay(1500); tick++ } }
    var confirmAll by remember { mutableStateOf(false) }
    var arranging by keepState("arranging") { false }
    val list = tick.let { deviceOrder(app) }
    fun playable(s: Saved) = app.downloads.progress(s).state == SavedState.DONE && File(s.file).isFile
    fun itemOf(s: Saved, start: Long) = PlayItem(s.video.id, s.video.title, File(s.file).toURI().toString(), online = !offline, startMs = start)
    /** Plays the device's playlist from `first` (or shuffled), each saved video after the other. */
    fun playList(first: Saved?, shuffle: Boolean = false) {
        var ready = list.filter { playable(it) }
        if (ready.isEmpty()) { context.toast("Nothing downloaded yet"); return }
        if (shuffle) ready = ready.shuffled()
        val from = first?.takeIf { it in ready } ?: ready.first()
        val start = if (first != null && app.shared.resumePlayback) app.prefs.position(from.video.id) else 0L
        val items = ready.map { itemOf(it, 0L) }
        nav.go(Route.Player(itemOf(from, start).copy(playlist = items)))
    }
    fun move(s: Saved, by: Int) {
        val ids = list.map { it.video.id }.toMutableList()
        val i = ids.indexOf(s.video.id); val j = i + by
        if (i < 0 || j !in ids.indices) return
        ids.add(j, ids.removeAt(i))
        app.ui.offlineOrder = ids
    }
    Screen(
        title = "Downloads",   // 4.6.0: the usual name (it was "On this device")
        subtitle = "${list.size} videos" + if (offline) " · offline" else "",
        actions = {
            if (offline) TextButton(onClick = onSignIn) { Text("Sign in") }
            if (list.isNotEmpty()) {
                IconButton(onClick = { playList(null) }) { Icon(Ic.Play, "Play all") }
                IconButton(onClick = { playList(null, shuffle = true) }) { Icon(Ic.Shuffle, "Shuffle") }
                OverflowMenu(listOf(
                    MenuItem(if (arranging) "Done arranging" else "Arrange the order", Ic.Drag) { arranging = !arranging },
                    MenuItem(if (app.ui.offlineLoop) "Repeat the list: on" else "Repeat the list: off", Ic.Repeat) { app.ui.offlineLoop = !app.ui.offlineLoop },
                    MenuItem("Newest first", Ic.SortDesc) { app.ui.offlineOrder = app.downloads.items.sortedByDescending { it.addedAt }.map { it.video.id } },
                    MenuItem("By title", Ic.SortAsc) { app.ui.offlineOrder = app.downloads.items.sortedBy { it.video.title.lowercase() }.map { it.video.id } },
                    MenuItem("Delete all downloads", Ic.Trash, danger = true) { confirmAll = true },
                ))
            }
        },
    ) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            if (offline) Surface(color = MaterialTheme.colorScheme.secondaryContainer, modifier = Modifier.fillMaxWidth()) {
                Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text("Not connected to your server — your downloads still play.", modifier = Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
                    TextButton(onClick = onRetry) { Text("Try again") }
                }
            }
            // 4.6.0: how much room the downloads take, and what's left on the device
            if (list.isNotEmpty()) tick.let {
                val used = list.sumOf { s -> File(s.file).takeIf { it.isFile }?.length() ?: 0L }
                val dir = context.getExternalFilesDir("videos")
                val free = dir?.let { d -> runCatching { android.os.StatFs(d.path).availableBytes }.getOrNull() }
                val total = dir?.let { d -> runCatching { android.os.StatFs(d.path).totalBytes }.getOrNull() }
                Surface(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp), shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.surfaceContainerHigh) {
                    Column(Modifier.padding(12.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("${list.count { playable(it) }} downloaded · ${Fmt.bytes(used.toDouble())}", style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
                            if (free != null) Text("${Fmt.bytes(free.toDouble())} free", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        if (total != null && total > 0 && free != null) {
                            val usedShare = (used.toFloat() / total).coerceIn(0f, 1f)
                            val otherShare = ((total - free - used).toFloat() / total).coerceIn(0f, 1f - usedShare)
                            Row(Modifier.fillMaxWidth().padding(top = 8.dp).height(8.dp).clip(MaterialTheme.shapes.small).background(MaterialTheme.colorScheme.surfaceVariant)) {
                                if (usedShare > 0f) Box(Modifier.fillMaxHeight().weight(usedShare.coerceAtLeast(0.005f)).background(MaterialTheme.colorScheme.primary))
                                if (otherShare > 0f) Box(Modifier.fillMaxHeight().weight(otherShare).background(MaterialTheme.colorScheme.outline))
                                val rest = 1f - usedShare.coerceAtLeast(0.005f) - otherShare
                                if (rest > 0f) Box(Modifier.fillMaxHeight().weight(rest))
                            }
                            Hint("Downloads · other apps and files · free, of ${Fmt.bytes(total.toDouble())} on this device")
                        }
                    }
                }
            }
            if (list.isEmpty()) Empty("Nothing downloaded yet. A video's ⋮ menu (or the Download button on its page) keeps it on this device, to watch without a connection.", Ic.Download)
            else Hint(if (arranging) "Move videos up or down: this is the order the list plays in."
                else "Your device's playlist: ▶ plays them all in this order" + (if (app.ui.offlineLoop) ", again and again" else "") + "; tapping a video plays from there.",
                Modifier.padding(horizontal = 16.dp, vertical = 4.dp))
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                items(list, key = { it.video.id }) { s: Saved ->
                    val progress = tick.let { app.downloads.progress(s) }
                    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable {
                        if (playable(s)) playList(s) else context.toast("Not downloaded yet")
                    }.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.width(140.dp).aspectRatio(16f / 9f).clip(MaterialTheme.shapes.small)) {
                            Thumb(s.thumb.ifEmpty { null }?.let { File(it) }, Modifier.fillMaxSize())
                            if (s.video.duration.isNotEmpty()) Badge(Fmt.shortDuration(s.video.duration), Modifier.align(Alignment.BottomEnd).padding(3.dp))
                        }
                        Column(Modifier.weight(1f).padding(horizontal = 10.dp)) {
                            Text(s.video.title, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium)
                            when (progress.state) {
                                SavedState.RUNNING -> {
                                    LinearProgressIndicator(progress = { progress.share }, modifier = Modifier.fillMaxWidth().padding(top = 4.dp))
                                    Hint(Fmt.bytes(progress.done.toDouble()) + if (progress.total > 0) " of " + Fmt.bytes(progress.total.toDouble()) else "")
                                }
                                SavedState.DONE -> Hint(listOf(s.video.creator, Fmt.bytes(File(s.file).length().toDouble())).filter { it.isNotEmpty() }.joinToString(" · "))
                                SavedState.FAILED -> Text("Download failed", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                        if (arranging) {
                            IconButton(onClick = { move(s, -1) }) { Icon(Ic.ArrowUp, "Earlier") }
                            IconButton(onClick = { move(s, 1) }) { Icon(Ic.ArrowDown, "Later") }
                        } else IconButton(onClick = { app.downloads.remove(s.video.id) }) { Icon(Ic.Trash, "Delete from this device") }
                    }
                }
            }
        }
    }
    if (confirmAll) ConfirmDialog("Delete all downloads?", "The videos stay on the server; only the copies on this device go.", confirm = "Delete", danger = true,
        onDismiss = { confirmAll = false }) { app.downloads.removeAll() }
}

/** Add videos by their page addresses (one per line). */
@Composable
fun AddScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var text by keepState("text") { "" }
    var results by keepState("results") { listOf<Pair<String, String>>() }
    var busy by remember { mutableStateOf(false) }
    Screen(title = "Add videos") { pad ->
        Column(Modifier.padding(pad).padding(16.dp).verticalScroll(rememberScrollState())) {
            Text("Paste video page addresses (PMVHaven, PornTubeAI, HMVHaven), one per line.", style = MaterialTheme.typography.bodyMedium)
            Field(text, { text = it }, "Addresses", multiline = true, modifier = Modifier.fillMaxWidth().padding(vertical = 10.dp),
                keyboard = androidx.compose.ui.text.input.KeyboardType.Uri)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                PrimaryButton(if (busy) "Adding…" else "Add", enabled = !busy && text.isNotBlank(), icon = Ic.Plus) {
                    val urls = text.split(Regex("\\s+")).map { it.trim() }.filter { it.startsWith("http") }.distinct()
                    if (urls.isEmpty()) { context.toast("No addresses found"); return@PrimaryButton }
                    busy = true
                    entry.task(context) {
                        val out = ArrayList<Pair<String, String>>()
                        for (u in urls) {
                            out += u to try {
                                val r = app.api.post("/api/library", jo("url" to u))
                                when (r.str("outcome")) { "exists" -> "Already in the library"; "readded" -> "Added again"; else -> "Added — downloading" }
                            } catch (e: Exception) { errorText(e) }
                        }
                        results = out
                        text = ""
                        busy = false
                    }
                }
                GhostButton("Paste") {
                    val cm = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                    cm.primaryClip?.getItemAt(0)?.text?.toString()?.let { text = (text + "\n" + it).trim() }
                }
                if (app.session.can("tasks.view")) GhostButton("Tasks") { nav.go(Route.Tasks) }
            }
            results.forEach { (u, r) ->
                Column(Modifier.padding(top = 10.dp)) {
                    Text(u, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(r, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
                }
            }
            Hint("Tip: share a video page from your browser to PMV Nexus to add it.", Modifier.padding(top = 16.dp))
        }
    }
}

@Composable
fun NotificationsScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var problems by keepState("problems") { false }
    val load = rememberLoad("notes", problems) { app.api.get("/api/notifications", "problems" to problems) }
    OnLive(match = { c -> c == null || "notifications" in c }) { load.reload(quiet = true) }
    LaunchedEffect(load.data) {
        if (load.data?.objs("items")?.any { it.int("read") == 0 } == true) runCatching { app.api.post("/api/notifications/read", jo("ids" to null)) }
    }
    Screen(
        title = "Notifications",
        actions = {
            OverflowMenu(listOf(
                MenuItem(if (problems) "Show everything" else "Only problems", Ic.Filter) { problems = !problems },
                MenuItem("Clear all", Ic.Trash, danger = true) { entry.task(context) { app.api.delete("/api/notifications"); load.reload() } },
            ))
        },
    ) { pad ->
        LoadView(load, Modifier.padding(pad)) { d ->
            val items = d.objs("items")
            if (items.isEmpty()) Empty("No notifications.", Ic.Bell)
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                items(items, key = { it.int("id") }) { n ->
                    val color = when (n.str("level")) { "error" -> MaterialTheme.colorScheme.error; "warning" -> Color(0xFFF59E0B); "success" -> Color(0xFF22C55E); else -> MaterialTheme.colorScheme.primary }
                    Surface(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable(enabled = n.str("link").isNotEmpty()) {
                        val link = n.str("link")
                        if (link.startsWith("http")) runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(link))) }
                        else routeForLink(link)?.let { nav.go(it) }
                    }, color = MaterialTheme.colorScheme.surface, shape = MaterialTheme.shapes.medium) {
                        Row(Modifier.padding(12.dp)) {
                            Box(Modifier.width(4.dp).fillMaxWidth(0f).background(color))
                            Dot(color, 10.dp, Modifier.padding(top = 5.dp))
                            Column(Modifier.weight(1f).padding(start = 10.dp)) {
                                Text(n.str("title"), style = MaterialTheme.typography.bodyMedium)
                                if (n.str("body").isNotEmpty()) Text(n.str("body"), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                Text(Fmt.ago(n.num("created_at")), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                            IconButton(onClick = { entry.task(context) { app.api.delete("/api/notifications/${n.int("id")}"); load.reload(quiet = true) } }) { Icon(Ic.X, "Delete") }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun HelpScreen(tab: String) {
    val app = LocalApp.current
    var t by keepState("tab") { tab }
    val doc = rememberLoad("doc", t) {
        if (t == "about") null else parseMarkdown(app.api.get("/api/system/docs/$t").str("text"))
    }
    val info = rememberLoad("info") { app.api.get("/api/system/info") }
    Screen(title = "Help") { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            Segments(listOf("guide" to "Guide", "changelog" to "Changelog", "terms" to "Terms", "about" to "About"), t, Modifier.padding(horizontal = 12.dp, vertical = 6.dp)) { t = it }
            if (t == "about") {
                Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp)) {
                    val i = info.data
                    Text("PMV Nexus", style = MaterialTheme.typography.headlineSmall, color = MaterialTheme.colorScheme.primary)
                    InfoRow("Server version", i.str("version"))
                    InfoRow("This app", appVersion(LocalContext.current))
                    InfoRow("License", i.str("license"))
                    InfoRow("Python", i.str("python"))
                    InfoRow("System", i.str("platform"))
                    InfoRow("FFmpeg", i.str("ffmpeg"))
                    val ctx = LocalContext.current
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 12.dp)) {
                        listOf("Releases" to i.str("releases_url"), "Report an issue" to i.str("new_issue_url")).filter { it.second.isNotEmpty() }.forEach { (label, url) ->
                            GhostButton(label, icon = Ic.External) { runCatching { ctx.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url))) } }
                        }
                    }
                }
            } else LoadView(doc) { blocks ->
                LazyColumn(contentPadding = ListPadding) { items(blocks.orEmpty().size) { k -> MdView(blocks!![k]) } }
            }
        }
    }
}

/** The app's version (from the build: the server's VERSION file). */
@Suppress("DEPRECATION")
fun appVersion(context: android.content.Context): String =
    runCatching { context.packageManager.getPackageInfo(context.packageName, 0).versionName }.getOrNull() ?: ""
