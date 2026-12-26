package com.pmvnexus.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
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
import com.pmvnexus.app.Api
import com.pmvnexus.app.bool
import com.pmvnexus.app.dbl
import com.pmvnexus.app.int
import com.pmvnexus.app.jo
import com.pmvnexus.app.num
import com.pmvnexus.app.obj
import com.pmvnexus.app.objs
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import org.json.JSONObject
import java.io.File

/** What the video page shows of the details file (the web's lib/metadata.js normalizeMetadata). */
class VideoMeta(val creator: String, val uploadDate: String, val views: Double?, val rating: String, val likes: Double?, val favorites: Double?,
                val description: String, val tags: List<String>, val performers: List<String>, val music: List<String>, val flags: List<String>,
                val technical: JSONObject?)

fun videoMeta(meta: JSONObject?): VideoMeta? {
    meta ?: return null
    val raw = meta.has("uploader") || meta.has("_id")
    if (!raw) {
        return VideoMeta(meta.obj("creator").str("name"), meta.str("upload_date"), meta.num("views"), meta.str("rating_percent"), null, null,
            meta.str("description"), meta.strs("tags"), meta.strs("models"), meta.strs("music"), meta.strs("content_flags"), meta.obj("video_details"))
    }
    val flagNames = listOf("hasExplicitContent" to "Explicit content", "hasExtremeContent" to "Extreme content", "hasGayContent" to "Gay content",
        "hasTransContent" to "Trans content", "hasVoiceOver" to "Voice over", "seizureWarning" to "Seizure warning")
    val music = meta.optJSONArray("music")?.let { arr ->
        (0 until arr.length()).mapNotNull { i ->
            when (val m = arr.opt(i)) {
                is JSONObject -> if (m.has("artist") || m.has("song")) listOf(m.str("song"), m.str("artist")).filter { it.isNotEmpty() }.joinToString(" — ") else m.str("name")
                is String -> m
                else -> null
            }?.takeIf { it.isNotEmpty() }
        }
    } ?: emptyList()
    return VideoMeta(meta.str("uploader").ifEmpty { meta.str("uploaderUsername") }, meta.str("uploadDate").substringBefore("T"),
        meta.num("views"), meta.num("bayesianRating")?.let { "${it.toInt()}%" } ?: "", meta.num("likes"), meta.num("favorites"),
        meta.str("description"), meta.strs("tags"), meta.strs("starsTags"), music,
        flagNames.filter { meta.bool(it.first) }.map { it.second }, meta.obj("video_details"))
}

@Composable
fun VideoScreen(route: Route.Video) {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val id = route.id
    val enc = Api.enc(id)
    val dialogs = remember { ItemDialogState() }
    val itemLoad = rememberLoad("item", id) { app.api.get("/api/library/$enc/item") }
    val metaLoad = rememberLoad("meta", id) { runCatching { app.api.get("/api/library/$enc/metadata") }.getOrNull() ?: JSONObject() }
    val around = rememberLoad("around", id) {
        coroutineScope {
            val rel = async { runCatching { app.api.get("/api/library/$enc/related", "limit" to app.shared.relatedCount.coerceAtLeast(1), "order" to app.shared.relatedOrder).objs("items") }.getOrDefault(emptyList()) }
            val shared = async { runCatching { app.api.get("/api/library/$enc/shared-scenes").objs("items") }.getOrDefault(emptyList()) }
            Pair(rel.await(), shared.await())
        }
    }
    val favLoad = rememberLoad("fav", id) { app.api.get("/api/playlists/favorites", "item_id" to id).bool("favorite") }
    OnLive(match = { it == null || id in it }) { itemLoad.reload(quiet = true); metaLoad.reload(quiet = true) }

    val item = itemLoad.data
    val playable = item != null && item.isDone() && item.str("video_path").isNotEmpty() && !item.bool("file_missing")

    // start playing once it can play (the same video already playing carries on)
    LaunchedEffect(id, playable) {
        if (!playable || item == null) return@LaunchedEffect
        if (app.playback.current?.id == id) { app.playback.current?.let { app.playback.play(context, it.copy(queue = route.queue.ifEmpty { it.queue }, queueName = route.queueName.ifEmpty { it.queueName })) }; return@LaunchedEffect }
        val saved = app.downloads.find(id)
        val local = saved != null && app.downloads.playable(saved)
        val serverPos = item.obj("watch")?.let { w -> if (w.dbl("dur") > 0 && w.dbl("pos") / w.dbl("dur") < 0.95) w.dbl("pos") else 0.0 } ?: 0.0
        val start = when {
            route.startAt != null -> (route.startAt * 1000).toLong()
            app.shared.resumePlayback -> maxOf(app.prefs.position(id), (serverPos * 1000).toLong())
            else -> 0L
        }
        val q = route.queue.ifEmpty { around.data?.first?.map { it.str("id") }.orEmpty() }
        var uri = if (local) File(saved!!.file).toURI().toString() else app.api.streamUrl(id)
        var hls = false
        var sid = ""
        if (!local && app.ui.quality != "original" && app.session.featureOn("live_convert")) {
            runCatching { app.api.post("/api/library/$enc/live") }.getOrNull()?.let { r ->
                if (r.str("playlist").isNotEmpty()) { uri = app.api.abs(r.str("playlist")); hls = true; sid = r.str("session") }
            }
        }
        app.playback.play(context, PlayItem(id, item.title(), uri, online = true, startMs = start, queue = q, queueName = route.queueName, hls = hls, liveSession = sid))
    }
    DisposableEffect(id) {
        app.playback.onPage = id
        onDispose { if (app.playback.onPage == id) app.playback.onPage = "" }
    }

    Screen(
        title = item?.title() ?: "Video",
        actions = {
            IconButton(onClick = {
                entry.task(context) { val p = app.api.post("/api/library/discover"); nav.replace(Route.Video(p.str("id"))) }
            }) { Icon(Ic.Dice, "Random video") }
            if (item != null) OverflowMenu(itemActions(item, dialogs, onPage = true))
        },
    ) { pad ->
        when {
            item == null && itemLoad.error.isNotEmpty() -> ErrorBox(if (itemLoad.error.contains("404") || itemLoad.error.contains("not found", true)) "This video is not in the library." else itemLoad.error, onRetry = { itemLoad.reload() }, modifier = Modifier.padding(pad))
            item == null -> Loading(Modifier.padding(pad).fillMaxSize())
            else -> VideoBody(item, videoMeta(metaLoad.data), playable, around.data, favLoad, dialogs, Modifier.padding(pad))
        }
    }
    ItemDialogHost(dialogs) { itemLoad.reload(quiet = true) }
}

@Composable
private fun VideoBody(item: JSONObject, meta: VideoMeta?, playable: Boolean, around: Pair<List<JSONObject>, List<JSONObject>>?,
                      favLoad: LoadState<Boolean>, dialogs: ItemDialogState, modifier: Modifier) {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val id = item.str("id")
    val edits = item.obj("user_edits")
    fun edited(k: String) = edits?.has(k) == true
    val tags = if (item.strs("tags").isNotEmpty() || edited("tags")) item.strs("tags") else meta?.tags.orEmpty()
    val performers = if (item.strs("performers").isNotEmpty() || edited("performers")) item.strs("performers") else meta?.performers.orEmpty()
    val music = if (item.strs("music").isNotEmpty() || edited("music")) item.strs("music") else meta?.music.orEmpty()
    val flags = edits?.strs("flags") ?: meta?.flags.orEmpty()
    val description = if (edited("description")) edits?.strs("description")?.firstOrNull().orEmpty() else meta?.description.orEmpty()
    var fullDescription by remember { mutableStateOf(false) }
    var showTech by remember { mutableStateOf(false) }

    LazyColumn(modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 96.dp)) {
        item {
            if (playable) InlinePlayer()
            else Box(Modifier.fillMaxWidth().aspectRatio(16f / 9f)) {
                Thumb(item.thumbUrl(app.api), Modifier.fillMaxSize())
                Column(Modifier.align(Alignment.Center).padding(16.dp).clip(MaterialTheme.shapes.medium).background(Color(0xCC000000)).padding(12.dp)) {
                    Text(downloadStatus(item), color = Color.White)
                    if (item.str("status") == "downloading") LinearProgressIndicator(progress = { ((item.num("progress_percent") ?: 0.0) / 100).toFloat() }, modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                    if (item.isDone() && item.bool("file_missing") && app.session.can("videos.add") && item.str("site") != "local" && item.str("site_status") != "removed") {
                        TextButton(onClick = { entry.task(context, "Downloading it again — see Tasks") { app.api.post("/api/library/${Api.enc(id)}/redownload") } }) { Text("Download again") }
                    }
                }
            }
        }
        // 4.6.0: playing a playlist: what's next, to jump to, take out or move
        val cur = app.playback.current
        if (cur != null && cur.id == id && cur.queueName.isNotEmpty()) item { QueuePanel(cur.queueName, cur.queue) }
        item {
            Column(Modifier.padding(horizontal = 14.dp, vertical = 10.dp)) {
                Text(item.title(), style = MaterialTheme.typography.titleLarge)
                val line = buildList {
                    meta?.views?.let { add("${Fmt.compact(it)} views") }
                    meta?.uploadDate?.takeIf { it.isNotEmpty() }?.let { add("Uploaded $it") }
                    (meta?.rating?.takeIf { it.isNotEmpty() } ?: item.str("ratings").takeIf { it.isNotEmpty() })?.let { add("★ $it") }
                    meta?.likes?.let { add("${Fmt.compact(it)} likes") }
                    meta?.favorites?.let { add("${Fmt.compact(it)} favorites") }
                    Fmt.shortDuration(item.str("tech_duration")).takeIf { it.isNotEmpty() }?.let { add(it) }
                }
                if (line.isNotEmpty()) Text(line.joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                // actions
                Row(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    if (item.isDone()) {
                        val fav = favLoad.data == true
                        Chip(if (fav) "♥ Favorite" else "♡ Favorite", color = if (fav) Color(0xFFEC4899) else null, selected = fav) {
                            entry.task(context) {
                                app.api.post("/api/playlists/favorites", jo("item_id" to id, "on" to !fav))
                                favLoad.data = !fav
                            }
                        }
                        Chip("Playlist", icon = Ic.Playlist) { dialogs.open("playlist", item) }
                        if (app.session.can("library.stream")) {
                            val saved = app.downloads.find(id)
                            Chip(if (saved == null) "Download" else "Downloaded", icon = Ic.Download, selected = saved != null) {
                                if (saved == null) runCatching { app.downloads.start(com.pmvnexus.app.VideoItem.fromJson(item)) }
                                    .onSuccess { context.toast("Downloading — see the notifications") }.onFailure { context.toast(it.message ?: "Couldn't start", long = true) }
                                else nav.go(Route.Downloads)
                            }
                        }
                    }
                }
                item.workStatus()?.let { (label, kind) ->
                    Pill(label, if (kind == "failed") MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary, Modifier.padding(top = 8.dp))
                }
                if ((item.str("site_status").ifEmpty { "" }) == "removed") {
                    Text("💀 This video is gone from the site; your copy is unaffected.", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 6.dp))
                }
                // who made it
                val makers = item.makers()
                if (makers.isNotEmpty()) {
                    SectionTitle("By")
                    Chips { makers.forEach { c -> Chip(c, color = kindColor(app, "creator")) { nav.go(Route.Library(mapOf("creators" to listOf(c)), c)) } } }
                    val uploader = item.str("creator")
                    if (uploader.isNotEmpty() && makers.none { it.equals(uploader, true) }) Hint("Uploaded by $uploader")
                }
                if (performers.isNotEmpty()) {
                    SectionTitle("Performers")
                    Chips {
                        performers.forEach { p ->
                            val fav = app.session.isFavorite(p)
                            Chip((if (fav) "♥ " else "") + p, color = performerColor(app, p), dashed = item.obj("meta_added")?.strs("performers")?.any { it.equals(p, true) } == true) { nav.go(Route.Performer(p)) }
                        }
                    }
                }
                if (tags.isNotEmpty()) {
                    SectionTitle("Tags")
                    Chips { tags.forEach { t -> Chip(t, color = kindColor(app, "tag")) { nav.go(Route.Library(mapOf("tags" to listOf(t)), t)) } } }
                }
                if (music.isNotEmpty()) {
                    SectionTitle("Music")
                    Chips { music.forEach { m -> Chip("♪ $m", color = kindColor(app, "music")) { nav.go(Route.Library(mapOf("search" to listOf(m)), m)) } } }
                }
                if (flags.isNotEmpty()) {
                    SectionTitle("Content")
                    Chips { flags.forEach { f -> Chip(f) } }
                }
                if (description.isNotEmpty()) {
                    SectionTitle("Description")
                    Text(description, style = MaterialTheme.typography.bodyMedium, maxLines = if (fullDescription) Int.MAX_VALUE else 6, overflow = TextOverflow.Ellipsis)
                    if (description.length > 300) TextButton(onClick = { fullDescription = !fullDescription }) { Text(if (fullDescription) "Show less" else "Show more") }
                }
                if (edits != null && edits.length() > 0) {
                    Hint("✎ Edited by hand: " + edits.keys().asSequence().joinToString(", ") + " — kept when syncing or repairing.")
                }
                // PMVStash
                ScenePanel(item)
                // technical details
                val tech = meta?.technical
                if (tech != null && tech.length() > 0) {
                    SectionTitle("Technical details", trailing = { TextButton(onClick = { showTech = !showTech }) { Text(if (showTech) "Hide" else "Show") } })
                    if (showTech) {
                        tech.keys().forEach { k -> InfoRow(k, tech.str(k)) }
                        InfoRow("pHash", item.str("local_phash"))
                        InfoRow("File size", item.str("tech_filesize"))
                        InfoRow("Codec", item.str("tech_codec"))
                    }
                }
                FacesPanel(item)
            }
        }
        val shared = around?.second.orEmpty()
        if (shared.isNotEmpty()) {
            item { SectionTitle("Shares scenes with", Modifier.padding(horizontal = 14.dp)) }
            items(shared, key = { "s" + it.str("id") }) { v ->
                VideoRow(v, Modifier.padding(horizontal = 10.dp), thumbWidth = RelatedThumb) { nav.go(Route.Video(v.str("id"))) }
            }
        }
        val related = around?.first.orEmpty()
        if (related.isNotEmpty()) {
            item { SectionTitle("Related videos", Modifier.padding(horizontal = 14.dp)) }
            items(related, key = { "r" + it.str("id") }) { v ->
                VideoRow(v, Modifier.padding(horizontal = 10.dp), thumbWidth = RelatedThumb, menu = itemActions(v, dialogs)) {
                    nav.go(Route.Video(v.str("id"), queue = related.dropWhile { it.str("id") != v.str("id") }.drop(1).map { it.str("id") }))
                }
            }
        }
        item { MiniPlayerGap() }
    }
}

private fun downloadStatus(item: JSONObject): String = when {
    item.isDone() && item.bool("file_missing") -> "The video file is missing."
    item.str("status") == "fetching" -> "Fetching details…"
    item.str("status") == "pending" -> "Queued for download"
    item.str("status") == "downloading" -> "Downloading ${item.num("progress_percent")?.toInt() ?: 0}%" + item.str("speed").let { if (it.isNotEmpty()) " · $it" else "" }
    item.str("status") == "failed" -> "Download failed" + item.str("error").let { if (it.isNotEmpty()) ": $it" else "" }
    else -> item.str("status")
}


/** The video's PMVStash scene: the match, and finding / picking / undoing it. */
@Composable
fun ScenePanel(item: JSONObject) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val id = Api.enc(item.str("id"))
    val load = rememberLoad("scene", item.str("id")) { runCatching { app.api.get("/api/library/$id/scene") }.getOrNull() ?: JSONObject() }
    val d = load.data ?: return
    val canEdit = app.session.can("videos.edit")
    val status = d.str("status")
    if (!(status == "linked" || (canEdit && d.bool("configured")))) return
    var results by remember { mutableStateOf<List<JSONObject>?>(null) }
    var q by remember { mutableStateOf(item.title()) }
    fun post(path: String, body: JSONObject = JSONObject(), ok: String? = null) = entry.task(context, ok) {
        load.data = app.api.post("/api/library/$id/scene/$path", body)
    }
    SectionTitle("PMVStash")
    val scene = d.obj("scene")
    if (status == "linked" && scene != null) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Thumb(scene.str("image"), Modifier.width(120.dp).aspectRatio(16f / 9f).clip(MaterialTheme.shapes.small))
            Column(Modifier.weight(1f).padding(start = 10.dp)) {
                Text(scene.str("title"), style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                val by = mapOf("link" to "its PMVHaven link", "phash" to "its perceptual hash", "manual" to "you")[d.str("matched_by")] ?: d.str("matched_by")
                Hint(listOfNotNull("Matched by $by", d.num("distance")?.let { if (it == 0.0) "same hash" else "hash differs by ${it.toInt()} bits" },
                    d.num("duration_diff")?.let { if (it <= 1) "same length" else "length differs by ${it.toInt()} s" }).joinToString(" · "))
                if (d.bool("inexact") && !d.bool("confirmed")) Pill("Not exact — check it", MaterialTheme.colorScheme.tertiary)
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            TextButton(onClick = { runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(scene.str("url")))) } }) { Text("Open") }
            if (canEdit && d.bool("inexact") && !d.bool("confirmed")) TextButton(onClick = { post("confirm", ok = "Marked as right") }) { Text("Looks right") }
            if (canEdit) TextButton(onClick = { post("unlink", ok = "Match undone") }) { Text("Undo match") }
            if (app.session.isAdmin && d.bool("contribute")) TextButton(onClick = {
                entry.task(context) {
                    val fp = d.obj("fp_defaults") ?: JSONObject()
                    val r = app.api.post("/api/library/$id/scene/fingerprints", fp)
                    context.toast("${r.optJSONArray("sent")?.length() ?: 0} fingerprints sent")
                }
            }) { Text("Send fingerprints") }
        }
    } else {
        Hint(when (status) {
            "none" -> "Not found on PMVStash (looked ${Fmt.dateTime(d.num("checked_at"))})."
            "unlinked" -> "Match undone — pick a scene below to match it again."
            "review" -> "More than one scene could be this video: pick the right one."
            "unchecked" -> "Not looked up yet."
            else -> ""
        })
        val candidates = d.objs("candidates")
        candidates.forEach { s -> SceneRow(s) { post("link", jo("scene" to s.str("id")), "Matched") } }
        if (canEdit) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Field(q, { q = it }, "Find by title or scene address", modifier = Modifier.weight(1f), onDone = {
                    entry.task(context) { results = app.api.get("/api/library/$id/scene/search", "q" to q.trim()).objs("results") }
                })
                TextButton(onClick = { post("match") }) { Text("Look up now") }
            }
            results?.let { rs ->
                if (rs.isEmpty()) Hint("Nothing found.")
                rs.forEach { s -> SceneRow(s) { post("link", jo("scene" to s.str("id")), "Matched with “${s.str("title")}”"); results = null } }
            }
        }
    }
}

@Composable
private fun SceneRow(s: JSONObject, onPick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable(onClick = onPick).padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Thumb(s.str("image"), Modifier.width(96.dp).aspectRatio(16f / 9f).clip(MaterialTheme.shapes.small))
        Column(Modifier.weight(1f).padding(start = 8.dp)) {
            Text(s.str("title").ifEmpty { s.str("id") }, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium)
            Hint(listOf(s.str("studio"), s.str("date"), s.num("duration")?.let { Fmt.duration(it) } ?: "",
                s.num("distance")?.let { if (it == 0.0) "same hash" else "hash differs by ${it.toInt()} bits" } ?: "").filter { it.isNotEmpty() }.joinToString(" · "))
        }
        Text("This one", color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.labelLarge)
    }
}

/** Faces found in the video (Management -> Faces on): matches waiting for you, approve / not them. */
@Composable
fun FacesPanel(item: JSONObject) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    if (!app.session.can("performers.manage") || app.session.summary?.optBoolean("faces") != true) return
    val id = item.str("id")
    val load = rememberLoad("faces", id) { runCatching { app.api.get("/api/library/${Api.enc(id)}/faces") }.getOrNull() ?: JSONObject() }
    val d = load.data ?: return
    val matches = d.objs("suggested")
    if (matches.isEmpty()) return
    SectionTitle("Faces found")
    matches.forEach { m ->
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 3.dp)) {
            Thumb(app.api.abs(m.str("crop")), Modifier.width(56.dp).aspectRatio(1f).clip(MaterialTheme.shapes.small))
            Column(Modifier.weight(1f).padding(start = 8.dp)) {
                Text(m.obj("performer").str("name").ifEmpty { m.str("performer_id") }, style = MaterialTheme.typography.bodyMedium)
                Hint(listOfNotNull("score ${m.int("score")}", m.num("at")?.let { "at " + Fmt.duration(it) }).joinToString(" · "))
            }
            val pid = m.str("performer_id")
            TextButton(onClick = {
                entry.task(context, "Added to the video") { app.api.post("/api/faces/matches/${Api.enc(id)}/${Api.enc(pid)}", jo("action" to "approve")); load.reload(true) }
            }) { Text("Approve") }
            TextButton(onClick = {
                entry.task(context, "Not them") { app.api.post("/api/faces/matches/${Api.enc(id)}/${Api.enc(pid)}", jo("action" to "reject")); load.reload(true) }
            }) { Text("Not them") }
        }
    }
}

/** Number of related videos to ask for. */
fun Int.atLeast(n: Int) = if (this < n) n else this


/** 4.6.0: the playlist being played: the videos after this one (the playback's queue). */
@Composable
private fun QueuePanel(name: String, queue: List<String>) {
    val app = LocalApp.current
    val nav = LocalNav.current
    var open by keepState("queueOpen") { true }
    // titles and thumbnails: from the playlist they came from, else asked for (a few at a time)
    val missing = queue.take(40).filter { it !in app.playback.known }
    var tick by remember { mutableStateOf(0) }
    LaunchedEffect(missing) {
        missing.take(12).forEach { mid -> runCatching { app.playback.known[mid] = app.api.get("/api/library/${Api.enc(mid)}") }; tick++ }
    }
    Surface(Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 6.dp), shape = MaterialTheme.shapes.medium,
        color = MaterialTheme.colorScheme.surfaceContainerHigh) {
        Column(Modifier.padding(10.dp)) {
            Row(Modifier.fillMaxWidth().clickable { open = !open }, verticalAlignment = Alignment.CenterVertically) {
                Icon(Ic.Playlist, null, Modifier.size(18.dp), tint = MaterialTheme.colorScheme.primary)
                Column(Modifier.weight(1f).padding(start = 8.dp)) {
                    Text(name, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Hint(if (queue.isEmpty()) "This is the last video" else "${queue.size} more" + if (app.ui.autoplayNext) "" else " · autoplay is off")
                }
                TextButton(onClick = { app.playback.clearPlaylist() }) { Text("Stop the playlist") }
                Icon(if (open) Ic.ArrowUp else Ic.ArrowDown, if (open) "Hide" else "Show", Modifier.size(18.dp))
            }
            if (open) tick.let {
                queue.take(40).forEachIndexed { i, qid ->
                    val v = app.playback.known[qid]
                    Row(Modifier.fillMaxWidth().clickable { nav.replace(Route.Video(qid, queue = queue.drop(i + 1), queueName = name)) }.padding(vertical = 3.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Text("${i + 1}", modifier = Modifier.width(24.dp), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Box(Modifier.width(88.dp).aspectRatio(16f / 9f).clip(MaterialTheme.shapes.small)) { Thumb(v?.thumbUrl(app.api), Modifier.fillMaxSize()) }
                        Text(v?.title() ?: "…", maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f).padding(horizontal = 8.dp))
                        IconButton(onClick = { app.playback.setQueue(queue.toMutableList().also { l -> if (i > 0) l.add(i - 1, l.removeAt(i)) }) }, enabled = i > 0) { Icon(Ic.ArrowUp, "Earlier", Modifier.size(18.dp)) }
                        IconButton(onClick = { app.playback.setQueue(queue.filterIndexed { j, _ -> j != i }) }) { Icon(Ic.X, "Take out", Modifier.size(18.dp)) }
                    }
                }
                if (queue.size > 40) Hint("…and ${queue.size - 40} more")
            }
        }
    }
}
