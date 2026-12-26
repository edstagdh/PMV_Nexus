package com.pmvnexus.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.Request
import org.json.JSONObject

/**
 * 4.4.0: the server's live updates (GET /api/events, Server-Sent Events): which library items (or
 * other parts: "radar", "playlists", ...) changed, and the library summary. Open while the app is
 * on screen; pages reload what they show when something of theirs changed.
 */
class Live(private val api: Api, private val session: Session) {
    /** The ids (and part names) that changed; null = too much changed, reload everything. */
    private val _changes = MutableSharedFlow<List<String>?>(extraBufferCapacity = 32)
    val changes: SharedFlow<List<String>?> = _changes
    var connected by mutableStateOf(false)
        private set
    var serverVersion by mutableStateOf("")
        private set
    var host by mutableStateOf("")
        private set
    private var job: Job? = null
    private var call: okhttp3.Call? = null

    fun start(scope: CoroutineScope) {
        if (job?.isActive == true) return
        job = scope.launch {
            var wait = 2_000L
            var first = true
            while (isActive) {
                if (api.base.isEmpty() || session.user == null) { delay(3_000); continue }
                try {
                    withContext(Dispatchers.IO) { read(first) }
                    wait = 2_000L
                } catch (_: Exception) {
                    // the server went away or restarted: try again, a little later each time
                }
                connected = false
                first = false
                delay(wait)
                wait = (wait * 2).coerceAtMost(30_000L)
            }
        }
    }

    fun stop() {
        job?.cancel()
        job = null
        call?.cancel()
        call = null
        connected = false
    }

    private fun read(first: Boolean) {
        val req = Request.Builder().url(api.url("/api/events")).header("Accept", "text/event-stream").get().build()
        val c = api.streamClient.newCall(req)
        call = c
        c.execute().use { r ->
            if (!r.isSuccessful) throw java.io.IOException("events ${r.code}")
            val source = r.body?.source() ?: return
            var event = ""
            val data = StringBuilder()
            while (!source.exhausted()) {
                val line = source.readUtf8Line() ?: break
                when {
                    line.startsWith("event:") -> event = line.substring(6).trim()
                    line.startsWith("data:") -> data.append(line.substring(5).trim())
                    line.isEmpty() -> {
                        if (data.isNotEmpty()) handle(event, data.toString(), first)
                        event = ""
                        data.setLength(0)
                    }
                }
            }
        }
    }

    private fun handle(event: String, data: String, first: Boolean) {
        val o = runCatching { JSONObject(data) }.getOrNull() ?: return
        when (event) {
            "hello" -> {
                connected = true
                serverVersion = o.str("version")
                host = o.str("host")
                o.obj("summary")?.let { session.summary = it }
                if (!first) _changes.tryEmit(null)     // reconnected: something may have changed meanwhile
            }
            "library" -> {
                o.obj("summary")?.let { session.summary = it }
                val changed = o.optJSONArray("changed")
                _changes.tryEmit(changed?.strs())
            }
        }
    }
}
