package com.pmvnexus.app.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pmvnexus.app.Api
import com.pmvnexus.app.bool
import com.pmvnexus.app.dbl
import com.pmvnexus.app.int
import com.pmvnexus.app.jo
import com.pmvnexus.app.obj
import com.pmvnexus.app.objs
import com.pmvnexus.app.present
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import kotlinx.coroutines.launch
import org.json.JSONObject

/** Shows the dialog a video action opened (rename, details, thumbnail, re-encode, songs, playlist, remove, ...). */
@Composable
fun ItemDialogHost(d: ItemDialogState, onChanged: () -> Unit = {}) {
    val item = d.item
    val done = { d.close(); onChanged() }
    when (d.kind) {
        "rename" -> if (item != null) RenameDialog(item, d::close, done)
        "details" -> if (item != null) EditDetailsDialog(item, d::close, done)
        "thumbnail" -> if (item != null) ThumbnailDialog(item, d::close, done)
        "reencode" -> ReencodeDialog(item, d.ids, d::close, done)
        "songs" -> if (item != null) SongsDialog(item, d::close)
        "playlist" -> PlaylistPickDialog(item, d.ids, d::close)
        "remove" -> if (item != null) RemoveDialog(item, d::close, done)
        "mediainfo" -> if (item != null) MediaInfoDialog(item, d::close)
        "bulkedit" -> BulkEditDialog(d.ids, d::close, done)
    }
}

@Composable
private fun Busy(busy: Boolean) { if (busy) CircularProgressIndicator(Modifier.padding(8.dp)) }

@Composable
fun RenameDialog(item: JSONObject, onDismiss: () -> Unit, onDone: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var name by remember { mutableStateOf(item.str("title")) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Rename") },
        text = {
            Column {
                Field(name, { name = it }, "Title")
                Hint("The video's files are renamed to the file name pattern too.")
                if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
                Busy(busy)
            }
        },
        confirmButton = {
            TextButton(enabled = !busy && name.isNotBlank(), onClick = {
                busy = true
                scope.launch {
                    try {
                        app.api.post("/api/library/${Api.enc(item.str("id"))}/rename", jo("new_name" to name.trim()))
                        context.toast("Renamed")
                        onDone()
                    } catch (e: Exception) { error = errorText(e) } finally { busy = false }
                }
            }) { Text("Rename") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}

/** Hand-edited creators, performers, tags, music and content flags (kept through syncs). */
@Composable
fun EditDetailsDialog(item: JSONObject, onDismiss: () -> Unit, onDone: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val facets = app.session.summary?.obj("facets")
    val fields = listOf("creators" to "Creators", "performers" to "Performers", "tags" to "Tags", "music" to "Music (Song — Artist)", "flags" to "Content flags")
    val edits = item.obj("user_edits")
    val initial = remember {
        mapOf(
            "creators" to item.strs("creators"),
            "performers" to item.strs("performers").sortedWith(String.CASE_INSENSITIVE_ORDER),
            "tags" to item.strs("tags").sortedWith(String.CASE_INSENSITIVE_ORDER),
            "music" to item.strs("music"),
            "flags" to (edits?.strs("flags") ?: emptyList()),
        )
    }
    val values = remember { mutableStateOf(initial) }
    val reset = remember { mutableStateListOf<String>() }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Edit details") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                fields.forEach { (key, label) ->
                    val suggestions = when (key) {
                        "performers" -> facets.strs("performers"); "tags" -> facets.strs("tags"); "creators" -> facets.strs("creators"); else -> emptyList()
                    }
                    val named = key == "performers" || key == "tags"
                    NamesEditor(label, values.value[key] ?: emptyList(), suggestions,
                        color = when (key) { "tags" -> kindColor(app, "tag"); "music" -> kindColor(app, "music"); "creators" -> kindColor(app, "creator"); else -> null },
                        transform = { if (named) Fmt.capWords(it) else it }) { v ->
                        values.value = values.value + (key to if (named) v.sortedWith(String.CASE_INSENSITIVE_ORDER) else v)
                        reset.remove(key)
                    }
                    if (edits?.has(key) == true && key !in reset) {
                        TextButton(onClick = {
                            reset.add(key)
                            values.value = values.value + (key to (item.obj("site_values")?.strs(key) ?: emptyList()))
                        }) { Text("Use the site's ${label.lowercase().substringBefore(" (")}") }
                    }
                }
                if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
                Busy(busy)
            }
        },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                val body = JSONObject()
                fields.forEach { (key, _) ->
                    if (key in reset) body.put(key, JSONObject.NULL)
                    else if (values.value[key] != initial[key]) body.put(key, com.pmvnexus.app.ja(values.value[key] ?: emptyList()))
                }
                if (body.length() == 0) { onDismiss(); return@TextButton }
                busy = true
                scope.launch {
                    try {
                        app.api.patch("/api/library/${Api.enc(item.str("id"))}/details", body)
                        context.toast("Saved")
                        onDone()
                    } catch (e: Exception) { error = errorText(e) } finally { busy = false }
                }
            }) { Text("Save") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}

/** The thumbnail: one of the site's timeline frames, any moment of the video, the PMVStash cover, or back to the original. */
@Composable
fun ThumbnailDialog(item: JSONObject, onDismiss: () -> Unit, onDone: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val id = Api.enc(item.str("id"))
    var options by remember { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    val duration = item.seconds() ?: 0.0
    var at by remember { mutableFloatStateOf((duration / 3).toFloat()) }
    var shown by remember { mutableFloatStateOf(at) }
    LaunchedEffect(Unit) {
        try { options = app.api.get("/api/library/$id/thumbnail-options") } catch (e: Exception) { error = errorText(e) }
    }
    fun apply(body: JSONObject) {
        busy = true
        scope.launch {
            try {
                app.api.post("/api/library/$id/thumbnail", body)
                context.toast("Thumbnail updated")
                onDone()
            } catch (e: Exception) { error = errorText(e) } finally { busy = false }
        }
    }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Change thumbnail") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                if (duration > 0) {
                    Text("A moment of the video", style = MaterialTheme.typography.titleSmall)
                    Thumb(app.api.url("/api/library/$id/frame", listOf("t" to shown.toInt(), "w" to 640)), Modifier.fillMaxWidth().aspectRatio(16f / 9f).clip(MaterialTheme.shapes.small))
                    androidx.compose.material3.Slider(value = at, onValueChange = { at = it }, onValueChangeFinished = { shown = at },
                        valueRange = 0f..duration.toFloat())
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(Fmt.duration(at.toDouble()), modifier = Modifier.weight(1f))
                        TextButton(enabled = !busy, onClick = { apply(jo("source" to "frame", "seconds" to at.toDouble())) }) { Text("Use this frame") }
                    }
                }
                val o = options
                val timeline = o?.objs("timeline_thumbnails").orEmpty()
                if (timeline.isNotEmpty()) {
                    Text("The site's timeline", style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 10.dp))
                    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        timeline.forEach { t ->
                            Column(Modifier.width(140.dp).clip(MaterialTheme.shapes.small).clickable(enabled = !busy) {
                                apply(jo("source" to "timeline", "url" to t.str("url"), "seconds" to t.dbl("seconds")))
                            }) {
                                Thumb(t.str("url"), Modifier.fillMaxWidth().aspectRatio(16f / 9f))
                                Text(Fmt.duration(t.dbl("seconds")), style = MaterialTheme.typography.labelSmall)
                            }
                        }
                    }
                }
                if (o != null && o.str("stash_cover").isNotEmpty()) {
                    TextButton(enabled = !busy, onClick = { apply(jo("source" to "pmvstash")) }) { Text("Use the PMVStash cover") }
                }
                if (o != null && o.str("thumbnail_source", "original") != "original") {
                    TextButton(enabled = !busy, onClick = { apply(jo("source" to "original")) }) { Text("Revert to the original") }
                }
                if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
                Busy(busy || (o == null && error.isEmpty()))
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Close") } })
}

/** Re-encode one video (item) or the picked ones (ids): the codec and this time's settings. */
@Composable
fun ReencodeDialog(item: JSONObject?, ids: List<String>, onDismiss: () -> Unit, onDone: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var d by remember { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var codec by remember { mutableStateOf("hevc") }
    var crf by remember { mutableStateOf("") }
    var preset by remember { mutableStateOf("") }
    val toggles = remember { mutableStateOf(mapOf<String, Boolean>()) }
    LaunchedEffect(Unit) {
        try {
            val r = app.api.get("/api/reencode/defaults")
            d = r
            codec = r.str("codec", "hevc")
            toggles.value = listOf("copy_audio", "downscale", "remove_chapters", "keep_original_file").associateWith { r.bool(it) }
        } catch (e: Exception) { error = errorText(e) }
    }
    val dd = d
    LaunchedEffect(codec, dd) {
        if (dd != null) { crf = dd.obj(codec).str("crf"); preset = dd.obj(codec).str("preset") }
    }
    AlertDialog(onDismissRequest = onDismiss, title = { Text(if (item != null) "Re-encode" else "Re-encode ${ids.size} videos") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                if (dd == null) Busy(error.isEmpty()) else {
                    val enc = dd.obj("encoders")
                    val codecs = listOf("hevc" to "HEVC (H.265)", "av1" to "AV1", "h264" to "AVC (H.264)").filter { enc?.optBoolean(it.first, true) != false }
                    Segments(codecs.map { it.first to it.second.substringBefore(" ") }, codec) { codec = it }
                    Field(crf, { crf = it.filter { c -> c.isDigit() } }, "Quality (CRF; lower = better, bigger)", keyboard = androidx.compose.ui.text.input.KeyboardType.Number,
                        modifier = Modifier.fillMaxWidth().padding(top = 8.dp))
                    if (codec == "hevc" || codec == "h264") {
                        ChoiceRow("Preset", preset, dd.strs("hevc_presets").map { it to it }) { preset = it }
                    } else {
                        Field(preset, { preset = it.filter { c -> c.isDigit() } }, "Preset (0 = slowest, 13 = fastest)", keyboard = androidx.compose.ui.text.input.KeyboardType.Number)
                    }
                    listOf("copy_audio" to "Keep the audio as it is", "downscale" to "Make it 1080p when bigger", "remove_chapters" to "Remove chapters", "keep_original_file" to "Keep the original file")
                        .forEach { (k, label) -> SwitchRow(label, toggles.value[k] == true) { v -> toggles.value = toggles.value + (k to v) } }
                }
                if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
                Busy(busy)
            }
        },
        confirmButton = {
            TextButton(enabled = dd != null && !busy, onClick = {
                val defaults = dd ?: return@TextButton
                val options = JSONObject()
                if (crf.isNotEmpty() && crf != defaults.obj(codec).str("crf")) options.put("crf", crf.toInt())
                if (preset.isNotEmpty() && preset != defaults.obj(codec).str("preset")) options.put("preset", preset)
                toggles.value.forEach { (k, v) -> if (v != defaults.bool(k)) options.put(k, v) }
                val body = jo("codec" to codec)
                if (options.length() > 0) body.put("options", options)
                busy = true
                scope.launch {
                    try {
                        if (item != null) {
                            if (Fmt.codec(item.str("tech_codec")).lowercase().let { c -> (c == "avc" && codec == "h264") || c == codec }) body.put("same_codec", true)
                            app.api.post("/api/library/${Api.enc(item.str("id"))}/reencode", body)
                            context.toast("Queued for re-encode")
                        } else {
                            body.put("ids", com.pmvnexus.app.ja(ids))
                            val r = app.api.post("/api/bulk/reencode", body)
                            context.toast("Queued ${r.int("queued")}, skipped ${r.optJSONArray("skipped")?.length() ?: 0}")
                        }
                        onDone()
                    } catch (e: Exception) { error = errorText(e) } finally { busy = false }
                }
            }) { Text("Re-encode") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}

/** Songs heard in the video: scan, and add or dismiss what was found. */
@Composable
fun SongsDialog(item: JSONObject, onDismiss: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val id = Api.enc(item.str("id"))
    var data by remember { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf("") }
    var method by remember { mutableStateOf("") }
    var tick by remember { mutableStateOf(0) }
    LaunchedEffect(tick) {
        try {
            val r = app.api.get("/api/library/$id/songs")
            data = r
            if (method.isEmpty()) method = r.str("method", "shazam")
        } catch (e: Exception) { error = errorText(e) }
        if (data?.present("running") == true) { kotlinx.coroutines.delay(3000); tick++ }
    }
    fun act(path: String, body: JSONObject = JSONObject()) {
        scope.launch {
            try { app.api.post(path, body); tick++ } catch (e: Exception) { context.toast(errorText(e), long = true) }
        }
    }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Find songs") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                val r = data
                if (r == null) Busy(error.isEmpty()) else {
                    val music = r.strs("music")
                    if (music.isNotEmpty()) { Text("Music now", style = MaterialTheme.typography.titleSmall); music.forEach { Text("♪ $it") } }
                    val sugg = r.objs("suggestions")
                    if (sugg.isNotEmpty()) {
                        Text("Found", style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 8.dp))
                        sugg.forEach { s ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(s.str("label"), modifier = Modifier.weight(1f))
                                TextButton(onClick = { act("/api/songs/${s.int("id")}/add", jo("label" to s.str("label"))) }) { Text("Add") }
                                TextButton(onClick = { act("/api/songs/${s.int("id")}/dismiss") }) { Text("No") }
                            }
                        }
                    }
                    val running = r.present("running")
                    if (running) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(Modifier.padding(8.dp))
                            Text("Listening…", modifier = Modifier.weight(1f))
                            TextButton(onClick = { act("/api/library/$id/songs/stop") }) { Text("Stop") }
                        }
                    } else if (r.bool("scannable", true)) {
                        val methods = buildList {
                            add("shazam" to "Shazam")
                            if (r.bool("gemini")) { add("shazam_gemini" to "Shazam, then Gemini for what it misses"); add("both" to "Shazam and Gemini"); add("gemini" to "Gemini") }
                        }
                        ChoiceRow("How", method, methods) { method = it }
                        PrimaryButton("Listen for songs", icon = Ic.Music) { act("/api/library/$id/songs/scan", jo("method" to method)) }
                    }
                    r.obj("last_scan")?.let { Hint("Last scan: " + Fmt.dateTime(it.dbl("at").takeIf { x -> x > 0 } ?: it.dbl("finished_at"))) }
                }
                if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Close") } })
}

/** Add one video (item) or the picked ones (ids) to playlists, or start a new one. */
@Composable
fun PlaylistPickDialog(item: JSONObject?, ids: List<String>, onDismiss: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var lists by remember { mutableStateOf<List<JSONObject>?>(null) }
    val inIt = remember { mutableStateListOf<String>() }
    var error by remember { mutableStateOf("") }
    var newName by remember { mutableStateOf("") }
    val itemIds = if (item != null) listOf(item.str("id")) else ids
    suspend fun load() {
        val r = app.api.get("/api/playlists")
        lists = r.objs("playlists").filter { it.bool("can_edit") && it.str("kind") == "manual" }
        if (item != null) {
            inIt.clear()
            inIt.addAll(app.api.get("/api/playlists/for-item/${Api.enc(item.str("id"))}").strs("playlist_ids"))
        }
    }
    LaunchedEffect(Unit) { try { load() } catch (e: Exception) { error = errorText(e) } }
    AlertDialog(onDismissRequest = onDismiss, title = { Text(if (item != null) "Add to playlist" else "Add ${ids.size} videos to a playlist") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                val ls = lists
                if (ls == null) Busy(error.isEmpty()) else {
                    if (ls.isEmpty()) Hint("You have no playlists of your own yet.")
                    ls.forEach { p ->
                        val pid = p.str("id")
                        val on = pid in inIt
                        Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable {
                            scope.launch {
                                try {
                                    if (on && item != null) {
                                        app.api.post("/api/playlists/${Api.enc(pid)}/items/remove", jo("item_ids" to itemIds)); inIt.remove(pid)
                                    } else {
                                        app.api.post("/api/playlists/${Api.enc(pid)}/items", jo("item_ids" to itemIds)); inIt.add(pid)
                                        context.toast("Added to “${p.str("name")}”")
                                    }
                                } catch (e: Exception) { context.toast(errorText(e), long = true) }
                            }
                        }.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(checked = on, onCheckedChange = null)
                            Column(Modifier.weight(1f)) {
                                Text(p.str("name"))
                                Text("${p.int("item_count")} videos" + if (p.str("visibility") == "public") " · shared" else "", style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                        Field(newName, { newName = it }, "New playlist", modifier = Modifier.weight(1f))
                        TextButton(enabled = newName.isNotBlank(), onClick = {
                            scope.launch {
                                try {
                                    app.api.post("/api/playlists", jo("name" to newName.trim(), "kind" to "manual", "visibility" to "private", "item_ids" to itemIds))
                                    context.toast("Playlist made")
                                    newName = ""
                                    load()
                                } catch (e: Exception) { context.toast(errorText(e), long = true) }
                            }
                        }) { Text("Make") }
                    }
                }
                if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Done") } })
}

@Composable
fun RemoveDialog(item: JSONObject, onDismiss: () -> Unit, onDone: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val hasFiles = item.str("video_path").isNotEmpty() || item.str("thumbnail_path").isNotEmpty()
    var deleteFiles by remember { mutableStateOf(true) }
    var busy by remember { mutableStateOf(false) }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Remove “${item.title()}”?") },
        text = {
            Column {
                Text("It leaves the library.")
                if (hasFiles) SwitchRow("Delete its files too", deleteFiles) { deleteFiles = it }
                Busy(busy)
            }
        },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                busy = true
                scope.launch {
                    try {
                        app.api.delete("/api/library/${Api.enc(item.str("id"))}", null, "delete_files" to (hasFiles && deleteFiles))
                        context.toast("Removed")
                        onDone()
                    } catch (e: Exception) { context.toast(errorText(e), long = true) } finally { busy = false }
                }
            }) { Text("Remove", color = MaterialTheme.colorScheme.error) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}

/** MediaInfo's report of the file. */
@Composable
fun MediaInfoDialog(item: JSONObject, onDismiss: () -> Unit) {
    val app = LocalApp.current
    var text by remember { mutableStateOf("") }
    var full by remember { mutableStateOf(false) }
    LaunchedEffect(full) {
        text = try { app.api.get("/api/library/${Api.enc(item.str("id"))}/mediainfo", "full" to if (full) 1 else 0).str("text") } catch (e: Exception) { errorText(e) }
    }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Technical details") },
        text = {
            Column {
                SwitchRow("Every field", full) { full = it }
                Box(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState()).border(BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant), MaterialTheme.shapes.small).padding(8.dp)) {
                    SelectionContainer { Text(text.ifEmpty { "…" }, fontFamily = FontFamily.Monospace, fontSize = 11.sp) }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Close") } })
}

/** Library -> pick -> Edit: add or remove tags, performers and music on many videos at once. */
@Composable
fun BulkEditDialog(ids: List<String>, onDismiss: () -> Unit, onDone: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val facets = app.session.summary?.obj("facets")
    val add = remember { mutableStateOf(mapOf("performers" to listOf<String>(), "tags" to listOf(), "music" to listOf())) }
    val remove = remember { mutableStateOf(mapOf("performers" to listOf<String>(), "tags" to listOf(), "music" to listOf())) }
    var busy by remember { mutableStateOf(false) }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Edit ${ids.size} videos") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                listOf("performers" to "Performers", "tags" to "Tags", "music" to "Music").forEach { (k, label) ->
                    val sugg = if (k == "music") emptyList() else facets.strs(k)
                    NamesEditor("$label to add", add.value[k] ?: emptyList(), sugg) { v -> add.value = add.value + (k to v) }
                    NamesEditor("$label to remove", remove.value[k] ?: emptyList(), sugg) { v -> remove.value = remove.value + (k to v) }
                }
                Busy(busy)
            }
        },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                val changes = JSONObject()
                for (k in listOf("performers", "tags", "music")) {
                    val a = add.value[k].orEmpty()
                    val r = remove.value[k].orEmpty()
                    if (a.isNotEmpty() || r.isNotEmpty()) changes.put(k, jo("add" to a, "remove" to r))
                }
                if (changes.length() == 0) { onDismiss(); return@TextButton }
                busy = true
                scope.launch {
                    try {
                        val r = app.api.post("/api/library/bulk-edit", jo("ids" to ids, "changes" to changes))
                        context.toast("Changed ${r.int("changed", ids.size)} videos")
                        onDone()
                    } catch (e: Exception) { context.toast(errorText(e), long = true) } finally { busy = false }
                }
            }) { Text("Save") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}
