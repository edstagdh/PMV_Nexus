package com.pmvnexus.app.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.material3.Checkbox
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.Api
import com.pmvnexus.app.NexusApp
import androidx.compose.foundation.layout.offset
import androidx.compose.ui.text.withStyle
import com.pmvnexus.app.Session
import com.pmvnexus.app.dbl
import com.pmvnexus.app.num
import com.pmvnexus.app.obj
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import org.json.JSONObject

// ------------------------------------------------------------------ a video (the server's item JSON)
fun JSONObject.title(): String = str("title").ifEmpty { str("url").ifEmpty { "Untitled" } }
fun JSONObject.thumbUrl(api: Api): String? = if (str("thumbnail_path").isNotEmpty() || str("thumbnail_updated_at").isNotEmpty())
    api.thumb(str("id"), str("thumbnail_updated_at")) else null
fun JSONObject.previewUrl(api: Api): String? = if (str("preview_path").isNotEmpty() && str("preview_path") != "false") api.preview(str("id"), str("preview_updated_at")) else null
/** How much of it you've watched (0..1). */
fun JSONObject.watchShare(): Float {
    val w = obj("watch") ?: return 0f
    val d = w.dbl("dur")
    return if (d > 0) (w.dbl("pos") / d).toFloat().coerceIn(0f, 1f) else 0f
}
fun JSONObject.isDone(): Boolean = str("status") == "done"
fun JSONObject.seconds(): Double? = Fmt.parseDuration(str("tech_duration"))
/** Who made it: its creators, or the uploader. */
fun JSONObject.makers(): List<String> = strs("creators").ifEmpty { listOfNotNull(str("creator").takeIf { it.isNotEmpty() }) }

/** Background work on a video (re-encode, repair, download), or null. */
fun JSONObject.workStatus(): Pair<String, String>? {
    val re = str("reencode_status")
    val rp = str("repair_status")
    return when {
        str("status") == "downloading" -> "Downloading ${num("progress_percent")?.toInt() ?: 0}%" to "busy"
        str("status") == "pending" -> "Waiting to download" to "queued"
        str("status") == "fetching" -> "Getting details…" to "queued"
        str("status") == "failed" -> ("Failed: " + str("error")).take(80) to "failed"
        re == "encoding" -> "Re-encoding ${num("reencode_progress_percent")?.toInt() ?: 0}%" to "busy"
        re == "queued" -> "Re-encode queued" to "queued"
        rp == "running" -> str("repair_progress_label").ifEmpty { "Repairing…" } to "busy"
        rp == "queued" -> "Repair queued" to "queued"
        re == "failed" -> "Re-encode failed" to "failed"
        rp == "failed" -> "Repair failed" to "failed"
        else -> null
    }
}

/** The colour of a performer's badge (by gender, My Settings -> Look on the web: chip colours). */
fun performerColor(app: NexusApp, name: String): Color =
    if (!app.shared.chipColorsOn) Color(0xFF94A3B8) else parseColor(app.shared.chipColor(app.session.gender(name)))
fun kindColor(app: NexusApp, kind: String): Color = if (!app.shared.chipColorsOn) Color(0xFF94A3B8) else parseColor(app.shared.chipColor(kind))

/** Columns of the video grid: your number, or by card size. */
fun videoColumns(prefs: com.pmvnexus.app.DevicePrefs, tv: Boolean): GridCells =
    if (prefs.columns > 0) GridCells.Fixed(prefs.columns)
    else GridCells.Adaptive(when (prefs.cardSize) { "s" -> if (tv) 180.dp else 130.dp; "l" -> if (tv) 320.dp else 240.dp; else -> if (tv) 240.dp else 170.dp })

// ------------------------------------------------------------------ cards
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun VideoCard(item: JSONObject, modifier: Modifier = Modifier, selected: Boolean = false, selecting: Boolean = false,
              menu: List<MenuItem> = emptyList(), onLongClick: (() -> Unit)? = null, onClick: () -> Unit) {
    val app = LocalApp.current
    val shows = app.ui.cardShows
    var focused by remember { mutableStateOf(false) }
    val border = when {
        selected -> BorderStroke(3.dp, MaterialTheme.colorScheme.primary)
        focused -> BorderStroke(3.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.8f))
        else -> BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
    }
    Surface(
        modifier.fillMaxWidth().onFocusChanged { focused = it.isFocused }.clip(MaterialTheme.shapes.medium)
            .combinedClickable(onClick = onClick, onLongClick = onLongClick),
        shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.surface, border = border,
    ) {
        Column {
            Box(Modifier.fillMaxWidth().aspectRatio(16f / 9f)) {
                Thumb(item.thumbUrl(app.api), Modifier.fillMaxSize())
                Row(Modifier.align(Alignment.BottomEnd).padding(5.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    if ("quality" in shows) Fmt.quality(item.str("tech_resolution")).takeIf { it.isNotEmpty() }?.let { Badge(it) }
                    if ("codec" in shows) Fmt.codec(item.str("tech_codec")).takeIf { it.isNotEmpty() }?.let { Badge(it) }
                    if ("size" in shows) item.str("tech_filesize").takeIf { it.isNotEmpty() }?.let { Badge(it) }
                    if ("duration" in shows) Fmt.shortDuration(item.str("tech_duration")).takeIf { it.isNotEmpty() }?.let { Badge(it) }
                }
                Row(Modifier.align(Alignment.TopStart).padding(5.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    if ("rating" in shows) item.str("ratings").takeIf { it.isNotEmpty() }?.let { Badge("★ $it") }
                    if (item.str("site_status") == "removed") Badge("💀", color = Color(0xCCDC2626))
                }
                if (selecting) {
                    Checkbox(checked = selected, onCheckedChange = null, modifier = Modifier.align(Alignment.TopEnd))
                }
                if ("watched" in shows && app.shared.watchedBar) {
                    val share = item.watchShare()
                    if (share > 0f) Box(Modifier.align(Alignment.BottomStart).fillMaxWidth(share).height(3.dp).background(MaterialTheme.colorScheme.primary))
                }
                item.workStatus()?.let { (label, kind) ->
                    Text(label, style = MaterialTheme.typography.labelSmall, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        color = Color.White, modifier = Modifier.align(Alignment.Center).padding(8.dp).clip(MaterialTheme.shapes.small)
                            .background(when (kind) { "failed" -> Color(0xCCB91C1C); "busy" -> Color(0xCC1D4ED8); else -> Color(0xCC3F3F46) })
                            .padding(horizontal = 8.dp, vertical = 3.dp))
                }
            }
            // 4.6.0: every card the same height -- the progress bar over the picture's edge, two lines of title
            // and one line under it always (empty or not)
            if (item.str("status") == "downloading") {
                LinearProgressIndicator(progress = { ((item.num("progress_percent") ?: 0.0) / 100.0).toFloat() }, modifier = Modifier.fillMaxWidth().height(3.dp).offset(y = (-3).dp))
            }
            Row(verticalAlignment = Alignment.Top) {
                Column(Modifier.weight(1f).padding(start = 10.dp, top = 8.dp, bottom = 8.dp, end = if (menu.isEmpty()) 10.dp else 0.dp)) {
                    Text(item.title(), style = MaterialTheme.typography.titleSmall, maxLines = 2, minLines = 2, overflow = TextOverflow.Ellipsis)
                    Text(cardLine(app, item, shows, MaterialTheme.colorScheme.onSurfaceVariant), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, minLines = 1, overflow = TextOverflow.Ellipsis)
                }
                if (menu.isNotEmpty() && !selecting) OverflowMenu(menu)
            }
        }
    }
}

/** A video as a row (the list view, related videos). */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun VideoRow(item: JSONObject, modifier: Modifier = Modifier, selected: Boolean = false, selecting: Boolean = false,
             menu: List<MenuItem> = emptyList(), thumbWidth: Int = 140, onLongClick: (() -> Unit)? = null, onClick: () -> Unit) {
    val app = LocalApp.current
    Row(
        modifier.fillMaxWidth().clip(MaterialTheme.shapes.small)
            .background(if (selected) MaterialTheme.colorScheme.primary.copy(alpha = 0.15f) else Color.Transparent)
            .combinedClickable(onClick = onClick, onLongClick = onLongClick).padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (selecting) Checkbox(checked = selected, onCheckedChange = null)
        Box(Modifier.width(thumbWidth.dp).aspectRatio(16f / 9f).clip(MaterialTheme.shapes.small)) {
            Thumb(item.thumbUrl(app.api), Modifier.fillMaxSize())
            Fmt.shortDuration(item.str("tech_duration")).takeIf { it.isNotEmpty() }?.let { Badge(it, Modifier.align(Alignment.BottomEnd).padding(3.dp)) }
            val share = item.watchShare()
            if (share > 0f && app.shared.watchedBar) Box(Modifier.align(Alignment.BottomStart).fillMaxWidth(share).height(3.dp).background(MaterialTheme.colorScheme.primary))
        }
        Column(Modifier.weight(1f).padding(horizontal = 10.dp)) {
            Text(item.title(), style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
            // 4.6.0: the creator and performers in their colours, as on the cards
            Text(cardLine(app, item, listOf("creator", "performers"), MaterialTheme.colorScheme.onSurfaceVariant), style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
            val tech = listOfNotNull(Fmt.quality(item.str("tech_resolution")).takeIf { it.isNotEmpty() }, item.str("tech_filesize").takeIf { it.isNotEmpty() }).joinToString(" · ")
            if (tech.isNotEmpty()) Text(tech, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
            item.workStatus()?.let { (label, kind) ->
                Text(label, style = MaterialTheme.typography.labelSmall, color = if (kind == "failed") MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary, maxLines = 1)
            }
        }
        if (menu.isNotEmpty() && !selecting) OverflowMenu(menu)
    }
}

// ------------------------------------------------------------------ what you can do with a video
/** The open dialog for a video (Dialogs.kt ItemDialogHost shows it). */
class ItemDialogState {
    var kind by mutableStateOf("")
    var item by mutableStateOf<JSONObject?>(null)
    var ids by mutableStateOf<List<String>>(emptyList())
    fun open(kind: String, item: JSONObject?, ids: List<String> = emptyList()) { this.kind = kind; this.item = item; this.ids = ids }
    fun close() { kind = ""; item = null; ids = emptyList() }
}

/** The web's lib/actions.js itemActions: who may do what, and when. */
@Composable
fun itemActions(item: JSONObject, dialogs: ItemDialogState, onPage: Boolean = false): List<MenuItem> {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val s: Session = app.session
    val id = Api.enc(item.str("id"))
    val out = ArrayList<MenuItem>()
    if (!onPage && item.isDone()) out += MenuItem("Open", Ic.Play) { nav.go(Route.Video(item.str("id"))) }
    if (item.isDone()) {
        if (s.can("library.stream")) {
            val saved = app.downloads.find(item.str("id"))
            if (saved == null) out += MenuItem("Download to this device", Ic.Download) {
                runCatching { app.downloads.start(com.pmvnexus.app.VideoItem.fromJson(item)) }
                    .onSuccess { context.toast("Downloading “${item.title()}” — see the notifications") }
                    .onFailure { context.toast(it.message ?: "Couldn't start the download", long = true) }
            } else out += MenuItem("Delete from this device", Ic.Trash) { app.downloads.remove(item.str("id")) }
        }
        if (s.can("videos.edit")) {
            out += MenuItem("Rename", Ic.Edit) { dialogs.open("rename", item) }
            out += MenuItem("Edit details", Ic.Tag) { dialogs.open("details", item) }
            out += MenuItem("Change thumbnail", Ic.Image) { dialogs.open("thumbnail", item) }
        }
        if (s.can("videos.maintain")) {
            val rp = item.str("repair_status")
            if (rp == "queued" || rp == "running") out += MenuItem("Cancel repair", Ic.X, danger = true) {
                entry.task(context, "Repair cancelled") { app.api.post("/api/library/$id/repair/cancel") }
            } else out += MenuItem(if (rp == "failed") "Retry Repair / update" else "Repair / update", Ic.Wrench) {
                entry.task(context, "Repair / update queued") { app.api.post("/api/library/$id/repair") }
            }
            val re = item.str("reencode_status")
            if (re == "queued" || re == "encoding") out += MenuItem("Cancel re-encode", Ic.X, danger = true) {
                entry.task(context, "Re-encode cancelled") { app.api.post("/api/library/$id/reencode/cancel") }
            } else if (s.featureOn("reencode")) out += MenuItem("Re-encode…", Ic.Cpu) { dialogs.open("reencode", item) }
        }
        if (s.can("songs.manage")) out += MenuItem("Find songs", Ic.Music) { dialogs.open("songs", item) }
        if (s.can("performers.manage") && s.summary?.optBoolean("faces") == true) out += MenuItem("Find faces", Ic.Face) {
            entry.task(context) {
                val r = app.api.post("/api/library/$id/faces/scan")
                context.toast(if (r.optBoolean("started")) "Finding faces in this video" else "Finding faces right after the scan that's running")
            }
        }
        if (s.can("library.view")) out += MenuItem("Add to playlist…", Ic.Playlist) { dialogs.open("playlist", item) }
        if (s.can("videos.edit") || s.can("videos.maintain") || s.can("settings.manage")) out += MenuItem("Technical details", Ic.Info) { dialogs.open("mediainfo", item) }
    }
    if (item.str("status") == "failed" && s.can("videos.add")) out += MenuItem("Retry download", Ic.Repeat) {
        entry.task(context, "Retrying") { app.api.post("/api/library/$id/retry") }
    }
    if (item.str("site") != "local" && item.str("url").startsWith("http")) out += MenuItem("Open on the site", Ic.External) {
        runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(item.str("url")))) }
    }
    if (item.str("url").startsWith("http")) out += MenuItem("Share link", Ic.Share) {
        val send = android.content.Intent(android.content.Intent.ACTION_SEND).setType("text/plain").putExtra(android.content.Intent.EXTRA_TEXT, item.str("url"))
        runCatching { context.startActivity(android.content.Intent.createChooser(send, item.title())) }
    }
    if (s.can("videos.delete")) out += MenuItem("Remove", Ic.Trash, danger = true) { dialogs.open("remove", item) }
    return out
}

/** A thin bar of buttons for the picked videos (Library -> select). */
@Composable
fun SelectionBar(count: Int, onClear: () -> Unit, onAll: () -> Unit, actions: List<MenuItem>) {
    Surface(color = MaterialTheme.colorScheme.primaryContainer, modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            androidx.compose.material3.IconButton(onClick = onClear) { Icon(Ic.X, "Stop picking") }
            Text("$count picked", style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
            androidx.compose.material3.TextButton(onClick = onAll) { Text("All") }
            OverflowMenu(actions, icon = Ic.More, description = "Actions")
        }
    }
}

/** Sizes for the small picture of a related video. */
val RelatedThumb = 128
@Composable
fun Gap(h: Int = 8) = Box(Modifier.size(h.dp))


/** 4.6.0: the line under a card's title: the creator and the performers in their own colours (My Settings ->
 *  Look -> Coloured badges; else the theme's), then views and when it was added. */
@Composable
fun cardLine(app: NexusApp, item: JSONObject, shows: List<String>, plain: Color): androidx.compose.ui.text.AnnotatedString {
    val creatorColor = if (app.shared.chipColorsOn) parseColor(app.shared.chipColor("creator")) else MaterialTheme.colorScheme.primary
    val others = if (app.shared.chipColorsOn) null else MaterialTheme.colorScheme.tertiary
    return androidx.compose.ui.text.buildAnnotatedString {
        var first = true
        fun sep() { if (!first) withStyle(androidx.compose.ui.text.SpanStyle(color = plain)) { append(" · ") }; first = false }
        if ("creator" in shows) item.makers().firstOrNull()?.let { c -> sep(); withStyle(androidx.compose.ui.text.SpanStyle(color = creatorColor, fontWeight = androidx.compose.ui.text.font.FontWeight.SemiBold)) { append(c) } }
        if ("performers" in shows) item.strs("performers").take(3).takeIf { it.isNotEmpty() }?.let { names ->
            sep()
            names.forEachIndexed { i, n ->
                if (i > 0) withStyle(androidx.compose.ui.text.SpanStyle(color = plain)) { append(", ") }
                withStyle(androidx.compose.ui.text.SpanStyle(color = others ?: performerColor(app, n))) { append(n) }
            }
        }
        if ("views" in shows) item.obj("site_stats")?.num("views")?.let { sep(); withStyle(androidx.compose.ui.text.SpanStyle(color = plain)) { append(Fmt.compact(it) + " views") } }
        if ("added" in shows) item.num("created_at")?.let { sep(); withStyle(androidx.compose.ui.text.SpanStyle(color = plain)) { append(Fmt.ago(it)) } }
    }
}
