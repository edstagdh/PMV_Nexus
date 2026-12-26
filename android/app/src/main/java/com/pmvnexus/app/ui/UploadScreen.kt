package com.pmvnexus.app.ui

import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.Api
import com.pmvnexus.app.ja
import com.pmvnexus.app.jo
import com.pmvnexus.app.num
import com.pmvnexus.app.obj
import com.pmvnexus.app.objs
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import kotlinx.coroutines.delay
import org.json.JSONObject

/**
 * Upload a video from this device: pick it, give its details (or a PMVHaven / PMVStash link whose
 * details it gets), send it; the server checks it, converts it when phones and browsers can't play
 * it (you pick the codec), and makes its thumbnail and preview.
 */
@Composable
fun UploadScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val facets = app.session.summary?.obj("facets")
    var file by keepState("file") { "" }
    var fileName by keepState("fileName") { "" }
    var fileSize by keepState("fileSize") { 0L }
    var mode by keepState("mode") { "manual" }
    var link by keepState("link") { "" }
    var stashLink by keepState("stashLink") { "" }
    var title by keepState("title") { "" }
    var creator by keepState("creator") { "" }
    var date by keepState("date") { "" }
    var description by keepState("description") { "" }
    var tags by keepState("tags") { listOf<String>() }
    var performers by keepState("performers") { listOf<String>() }
    var music by keepState("music") { listOf<String>() }
    var found by keepState("found") { null as JSONObject? }
    var state by keepState("state") { "idle" }    // idle | uploading | processing | convert | done | failed
    var error by keepState("error") { "" }
    var status by keepState("status") { null as JSONObject? }
    var uploadId by keepState("uid") { "" }
    var sent by remember { mutableLongStateOf(0L) }
    var codec by remember { mutableStateOf("hevc") }

    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        runCatching { context.contentResolver.takePersistableUriPermission(uri, android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION) }
        context.contentResolver.query(uri, null, null, null, null)?.use { c ->
            if (c.moveToFirst()) {
                val ni = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                val si = c.getColumnIndex(OpenableColumns.SIZE)
                fileName = if (ni >= 0) c.getString(ni) ?: "video" else "video"
                fileSize = if (si >= 0) c.getLong(si) else 0L
            }
        }
        file = uri.toString()
        if (title.isEmpty()) title = fileName.substringBeforeLast(".").replace('_', ' ')
        state = "idle"; error = ""
    }

    suspend fun follow() {
        while (true) {
            val s = app.api.get("/api/library/local/${Api.enc(uploadId)}")
            status = s
            when (s.str("state")) {
                "queued", "checking", "scanning", "remuxing", "converting", "finishing" -> { state = "processing"; delay(1000) }
                "needs_conversion" -> { state = "convert"; return }
                "done" -> { state = "done"; return }
                else -> { state = "failed"; error = s.str("message").ifEmpty { "The upload failed" }; return }
            }
        }
    }

    fun upload() {
        if (file.isEmpty() || title.isBlank()) return
        error = ""
        entry.task(context) {
            try {
                val body = jo("filename" to fileName, "size" to fileSize, "title" to title.trim(), "creator" to creator.trim(),
                    "upload_date" to date.trim().ifEmpty { null }, "description" to description, "tags" to tags, "performers" to performers,
                    "music" to music, "flags" to emptyList<String>(), "mode" to mode,
                    "link" to if (mode != "manual") link.trim() else "", "stash_link" to if (mode != "manual") stashLink.trim() else "")
                val start = app.api.post("/api/library/local", body)
                uploadId = start.str("upload_id")
                state = "uploading"
                sent = 0
                val r = app.api.upload("/api/library/local/${Api.enc(uploadId)}", context.contentResolver, Uri.parse(file), fileSize) { n -> sent = n }
                status = r
                if (r.str("state").isNotEmpty()) {
                    when (r.str("state")) { "done" -> state = "done"; "needs_conversion" -> state = "convert"; else -> follow() }
                } else follow()
            } catch (e: Exception) {
                state = "failed"; error = errorText(e)
            }
        }
    }

    Screen(title = "Upload") { pad ->
        Column(Modifier.padding(pad).padding(horizontal = 16.dp).verticalScroll(rememberScrollState()).padding(bottom = 96.dp)) {
            when (state) {
                "uploading" -> {
                    SectionTitle("Sending $fileName")
                    LinearProgressIndicator(progress = { if (fileSize > 0) (sent.toFloat() / fileSize).coerceIn(0f, 1f) else 0f }, modifier = Modifier.fillMaxWidth())
                    Hint("${Fmt.bytes(sent.toDouble())} of ${Fmt.bytes(fileSize.toDouble())} — keep the app open")
                }
                "processing" -> {
                    SectionTitle("The server is working on it")
                    LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                    Hint(mapOf("queued" to "Waiting in line…", "checking" to "Checking the file…", "scanning" to "Scanning for viruses…", "remuxing" to "Re-packing into MP4…",
                        "converting" to "Converting…", "finishing" to "Making the thumbnail and preview…")[status?.str("state")] ?: "Working…")
                    status?.num("percent")?.let { p -> LinearProgressIndicator(progress = { (p / 100).toFloat() }, modifier = Modifier.fillMaxWidth().padding(top = 6.dp)) }
                    GhostButton("Cancel", danger = true, modifier = Modifier.padding(top = 12.dp)) {
                        entry.task(context, "Upload cancelled") { app.api.delete("/api/library/local/${Api.enc(uploadId)}"); state = "idle" }
                    }
                }
                "convert" -> {
                    SectionTitle("Convert it?")
                    Text(status?.str("message")?.ifEmpty { null } ?: "Phones and browsers can't play this file as it is. Pick what to convert it to.")
                    Segments(listOf("hevc" to "HEVC", "h264" to "AVC (H.264)", "av1" to "AV1"), codec, Modifier.padding(vertical = 8.dp)) { codec = it }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        PrimaryButton("Convert", icon = Ic.Cpu) {
                            val (crf, preset) = when (codec) { "h264" -> 20 to "medium"; "av1" -> 32 to "8"; else -> 24 to "medium" }
                            entry.task(context) {
                                status = app.api.post("/api/library/local/${Api.enc(uploadId)}/convert", jo("codec" to codec, "crf" to crf, "preset" to preset))
                                follow()
                            }
                        }
                        GhostButton("Cancel", danger = true) { entry.task(context, "Upload cancelled") { app.api.delete("/api/library/local/${Api.enc(uploadId)}"); state = "idle" } }
                    }
                }
                "done" -> {
                    val item = status?.obj("item")
                    SectionTitle("Done")
                    Text("“${item?.title() ?: title}” is in the library.")
                    status?.objs("checks")?.forEach { c -> Hint(c.str("label").ifEmpty { c.str("name") } + ": " + c.str("result").ifEmpty { c.str("status") }) }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 10.dp)) {
                        if (item != null) PrimaryButton("Open it", icon = Ic.Play) { nav.go(Route.Video(item.str("id"))) }
                        GhostButton("Upload another") {
                            file = ""; fileName = ""; fileSize = 0; title = ""; creator = ""; date = ""; description = ""; tags = emptyList(); performers = emptyList(); music = emptyList()
                            link = ""; stashLink = ""; found = null; state = "idle"; status = null; uploadId = ""
                        }
                    }
                }
                else -> {
                    if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(top = 8.dp))
                    SectionTitle("The file")
                    Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                        Text(if (file.isEmpty()) "No file picked" else "$fileName · ${Fmt.bytes(fileSize.toDouble())}", modifier = Modifier.weight(1f))
                        GhostButton(if (file.isEmpty()) "Pick a video" else "Another", icon = Ic.Folder) { pick.launch(arrayOf("video/*")) }
                    }
                    SectionTitle("Its details")
                    Segments(listOf("manual" to "Typed in", "link" to "From a link", "link_details" to "Link + mine"), mode, Modifier.padding(bottom = 8.dp)) { mode = it }
                    if (mode != "manual") {
                        Field(link, { link = it }, "PMVHaven address", keyboard = androidx.compose.ui.text.input.KeyboardType.Uri)
                        Field(stashLink, { stashLink = it }, "PMVStash scene address (or as well)", keyboard = androidx.compose.ui.text.input.KeyboardType.Uri, modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                        GhostButton("Look it up", icon = Ic.Search, modifier = Modifier.padding(top = 6.dp)) {
                            entry.task(context) {
                                val r = app.api.post("/api/library/local/link", jo("link" to link.trim(), "stash_link" to stashLink.trim(), "title" to title, "creator" to creator,
                                    "upload_date" to date.ifEmpty { null }, "description" to description))
                                found = r
                                val d = r.obj("details")
                                if (mode == "link" && d != null) {
                                    title = d.str("title").ifEmpty { title }; creator = d.str("creator").ifEmpty { creator }; date = d.str("upload_date").ifEmpty { date }
                                    description = d.str("description").ifEmpty { description }
                                    tags = d.strs("tags").ifEmpty { tags }; performers = d.strs("performers").ifEmpty { performers }; music = d.strs("music").ifEmpty { music }
                                }
                            }
                        }
                        found?.let { r ->
                            val d = r.obj("details")
                            if (d != null) Hint("Found: " + d.str("title") + (if (d.str("creator").isNotEmpty()) " · " + d.str("creator") else ""))
                            r.objs("conflicts").forEach { c -> Hint("Differs — ${c.str("field")}: yours “${c.str("mine")}”, the site's “${c.str("site")}”") }
                        }
                    }
                    if (mode != "link") {
                        Field(title, { title = it }, "Title", modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                        Field(creator, { creator = it }, "Creator", modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                        Field(date, { date = it }, "Upload date (YYYY-MM-DD)", modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                        Field(description, { description = it }, "Description", multiline = true, modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                        NamesEditor("Performers", performers, facets.strs("performers"), transform = { Fmt.capWords(it) }) { performers = it }
                        NamesEditor("Tags", tags, facets.strs("tags"), transform = { Fmt.capWords(it) }) { tags = it }
                        NamesEditor("Music (Song — Artist)", music) { music = it }
                    }
                    PrimaryButton("Upload", enabled = file.isNotEmpty() && (title.isNotBlank() || mode == "link"), icon = Ic.Upload, modifier = Modifier.padding(top = 14.dp)) {
                        if (title.isBlank()) title = fileName.substringBeforeLast(".")
                        upload()
                    }
                    Hint("Big files take a while; keep the app open until it's sent.")
                }
            }
            if (state == "failed") GhostButton("Back", modifier = Modifier.padding(top = 10.dp)) { state = "idle" }
        }
    }
}

/** Unused: keeps ja imported for older builds. */
private fun unusedJa() = ja(emptyList<String>())
