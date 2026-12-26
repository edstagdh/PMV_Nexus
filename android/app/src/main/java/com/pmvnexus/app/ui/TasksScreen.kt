package com.pmvnexus.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.Api
import com.pmvnexus.app.bool
import com.pmvnexus.app.jo
import com.pmvnexus.app.num
import com.pmvnexus.app.obj
import com.pmvnexus.app.objs
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import org.json.JSONObject

/** Tasks: downloads, re-encodes, repairs (with their queues) and the server's jobs, live. */
@Composable
fun TasksScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val load = rememberLoad("tasks") {
        coroutineScope {
            val t = async { app.api.get("/api/library/tasks").objs("items") }
            val a = async { app.api.get("/api/library/activity") }
            Pair(t.await(), a.await())
        }
    }
    OnLive { load.reload(quiet = true) }
    LaunchedEffect(Unit) { while (true) { delay(4000); load.reload(quiet = true) } }
    var showFinished by remember { mutableStateOf(false) }
    val manage = app.session.can("tasks.manage")
    fun act(path: String, body: JSONObject? = null, ok: String? = null) = entry.task(context, ok) { app.api.post(path, body); load.reload(quiet = true) }
    Screen(title = "Tasks") { pad ->
        LoadView(load, Modifier.padding(pad)) { (items, activity) ->
            val summary = app.session.summary
            val reOrder = summary?.strs("reencode_queue_order").orEmpty()
            fun running(it: JSONObject) = it.str("status") == "downloading" || it.str("status") == "fetching" || it.str("reencode_status") == "encoding" || it.str("repair_status") == "running"
            fun failed(it: JSONObject) = it.str("status") == "failed" || it.str("reencode_status") == "failed" || it.str("repair_status") == "failed"
            val now = items.filter { running(it) }
            val waiting = items.filter { !running(it) && (it.str("status") == "pending" || it.str("reencode_status") == "queued" || it.str("repair_status") == "queued") }
                .sortedBy { reOrder.indexOf(it.str("id")).let { i -> if (i < 0) Int.MAX_VALUE else i } }
            val bad = items.filter { !running(it) && failed(it) }
            val jobsRunning = activity.objs("running")
            val finished = activity.objs("finished")
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                if (now.isEmpty() && waiting.isEmpty() && bad.isEmpty() && jobsRunning.isEmpty()) item { Empty("Nothing running.", Ic.Tasks) }
                if (jobsRunning.isNotEmpty()) {
                    item { SectionTitle("Running jobs") }
                    items(jobsRunning, key = { "j" + it.str("id") }) { a -> JobRow(a, manage) { act("/api/library/activity/${Api.enc(a.str("id"))}/stop", ok = "Stopping…") } }
                }
                if (now.isNotEmpty()) {
                    item { SectionTitle("Working on (${now.size})") }
                    items(now, key = { "n" + it.str("id") }) { v -> TaskRow(v, onClick = { nav.go(Route.Video(v.str("id"))) }, actions = buildList {
                        if (v.str("reencode_status") == "encoding" && app.session.can("videos.maintain")) add(MenuItem("Cancel re-encode", Ic.X, danger = true) { act("/api/library/${Api.enc(v.str("id"))}/reencode/cancel") })
                        if (v.str("repair_status") == "running" && app.session.can("videos.maintain")) add(MenuItem("Cancel repair", Ic.X, danger = true) { act("/api/library/${Api.enc(v.str("id"))}/repair/cancel") })
                    }) }
                }
                if (waiting.isNotEmpty()) {
                    item { SectionTitle("Waiting (${waiting.size})") }
                    items(waiting, key = { "w" + it.str("id") }) { v ->
                        val isDownload = v.str("status") == "pending"
                        val path = if (isDownload) "download/move" else "reencode/move"
                        TaskRow(v, onClick = { if (v.isDone()) nav.go(Route.Video(v.str("id"))) }, actions = buildList {
                            if (manage && (isDownload || v.str("reencode_status") == "queued")) {
                                add(MenuItem("To the top", Ic.ToTop) { act("/api/library/${Api.enc(v.str("id"))}/$path", jo("direction" to "top")) })
                                add(MenuItem("Up", Ic.ArrowUp) { act("/api/library/${Api.enc(v.str("id"))}/$path", jo("direction" to "up")) })
                                add(MenuItem("Down", Ic.ArrowDown) { act("/api/library/${Api.enc(v.str("id"))}/$path", jo("direction" to "down")) })
                                add(MenuItem("To the bottom", Ic.ToBottom) { act("/api/library/${Api.enc(v.str("id"))}/$path", jo("direction" to "bottom")) })
                            }
                            if (v.str("reencode_status") == "queued" && app.session.can("videos.maintain")) add(MenuItem("Cancel re-encode", Ic.X, danger = true) { act("/api/library/${Api.enc(v.str("id"))}/reencode/cancel") })
                            if (v.str("repair_status") == "queued" && app.session.can("videos.maintain")) add(MenuItem("Cancel repair", Ic.X, danger = true) { act("/api/library/${Api.enc(v.str("id"))}/repair/cancel") })
                            if (isDownload && app.session.can("videos.delete")) add(MenuItem("Remove", Ic.Trash, danger = true) { entry.task(context) { app.api.delete("/api/library/${Api.enc(v.str("id"))}", null, "delete_files" to true); load.reload(quiet = true) } })
                        })
                    }
                }
                if (bad.isNotEmpty()) {
                    item { SectionTitle("Failed (${bad.size})") }
                    items(bad, key = { "f" + it.str("id") }) { v -> TaskRow(v, onClick = { if (v.isDone()) nav.go(Route.Video(v.str("id"))) }, actions = buildList {
                        if (v.str("status") == "failed" && app.session.can("videos.add")) add(MenuItem("Retry", Ic.Repeat) { act("/api/library/${Api.enc(v.str("id"))}/retry", ok = "Queued again") })
                        if (v.str("reencode_status") == "failed" && app.session.can("videos.maintain")) add(MenuItem("Re-encode again", Ic.Cpu) { act("/api/library/${Api.enc(v.str("id"))}/reencode", jo()) })
                        if (v.str("repair_status") == "failed" && app.session.can("videos.maintain")) add(MenuItem("Repair again", Ic.Wrench) { act("/api/library/${Api.enc(v.str("id"))}/repair") })
                        if (app.session.can("videos.delete")) add(MenuItem("Remove", Ic.Trash, danger = true) { entry.task(context) { app.api.delete("/api/library/${Api.enc(v.str("id"))}", null, "delete_files" to true); load.reload(quiet = true) } })
                    }) }
                }
                val upcoming = activity.objs("upcoming")
                if (upcoming.isNotEmpty()) {
                    item { SectionTitle("Next scheduled") }
                    items(upcoming, key = { "u" + it.str("job_id") }) { u ->
                        Row(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
                            Text(u.str("name"), modifier = Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                            Text(Fmt.dateTime(u.num("next_run_at")), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
                if (finished.isNotEmpty()) {
                    item { SectionTitle("Finished today (${finished.size})", trailing = { TextButton(onClick = { showFinished = !showFinished }) { Text(if (showFinished) "Hide" else "Show") } }) }
                    if (showFinished) items(finished, key = { "d" + it.str("id") }) { a -> JobRow(a, false) {} }
                }
            }
        }
    }
}

@Composable
private fun TaskRow(v: JSONObject, onClick: () -> Unit, actions: List<MenuItem>) {
    Column {
        VideoRow(v, thumbWidth = 110, menu = actions, onClick = onClick)
        val pct = when {
            v.str("status") == "downloading" -> v.num("progress_percent")
            v.str("reencode_status") == "encoding" -> v.num("reencode_progress_percent")
            else -> null
        }
        if (pct != null) {
            LinearProgressIndicator(progress = { (pct / 100).toFloat() }, modifier = Modifier.fillMaxWidth())
            Hint(listOfNotNull("${pct.toInt()}%", v.str("speed").takeIf { it.isNotEmpty() } ?: v.str("reencode_speed").takeIf { it.isNotEmpty() },
                v.num("reencode_eta_seconds")?.let { "about " + Fmt.duration(it) + " left" }).joinToString(" · "))
        }
        if (v.str("error").isNotEmpty() && v.str("status") == "failed") Text(v.str("error"), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall, maxLines = 3)
        if (v.str("reencode_error").isNotEmpty() && v.str("reencode_status") == "failed") Text(v.str("reencode_error"), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall, maxLines = 3)
    }
}

@Composable
fun JobRow(a: JSONObject, canStop: Boolean, onStop: () -> Unit) {
    Panel {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(a.str("title"), style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                val line = listOfNotNull(a.str("stage").takeIf { it.isNotEmpty() }, a.str("detail").takeIf { it.isNotEmpty() },
                    if (a.num("done") != null && a.num("total") != null) "${a.num("done")!!.toLong()} / ${a.num("total")!!.toLong()}" else null,
                    a.str("summary").takeIf { it.isNotEmpty() && a.str("status") != "running" }).joinToString(" · ")
                if (line.isNotEmpty()) Hint(line)
                val status = a.str("status")
                if (status.isNotEmpty() && status != "running") Pill(status, when (status) { "failed" -> MaterialTheme.colorScheme.error; "stopped" -> MaterialTheme.colorScheme.tertiary; else -> MaterialTheme.colorScheme.primary })
                Hint(listOfNotNull(Fmt.ago(a.num("started_at")).takeIf { it.isNotEmpty() }?.let { "started $it" }, a.str("stopped_by").takeIf { it.isNotEmpty() }?.let { "stopped by $it" }).joinToString(" · "))
            }
            if (canStop && a.bool("can_stop") && a.str("status") == "running") IconButton(onClick = onStop) { Icon(Ic.Stop, "Stop") }
        }
        a.num("percent")?.let { p -> LinearProgressIndicator(progress = { (p / 100).toFloat() }, modifier = Modifier.fillMaxWidth().padding(top = 6.dp)) }
    }
}

/** Unused filler to keep a Box import meaningful in some builds. */
@Composable
private fun Nothing0() = Box(Modifier)
