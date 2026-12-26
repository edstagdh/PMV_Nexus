package com.pmvnexus.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.Api
import com.pmvnexus.app.bool
import com.pmvnexus.app.int
import com.pmvnexus.app.jo
import com.pmvnexus.app.num
import com.pmvnexus.app.obj
import com.pmvnexus.app.objs
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import org.json.JSONObject

@Composable
fun PlaylistsScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val load = rememberLoad("playlists") { app.api.get("/api/playlists").objs("playlists") }
    OnLive(match = { c -> c == null || "playlists" in c }) { load.reload(quiet = true) }
    var making by remember { mutableStateOf(false) }
    var show by keepState("show") { "all" }
    Screen(
        title = "Playlists",
        floating = { ExtendedFloatingActionButton(onClick = { making = true }, icon = { Icon(Ic.Plus, null) }, text = { Text("New playlist") }) },
    ) { pad ->
        Column(Modifier.padding(pad)) {
            Segments(listOf("all" to "All", "mine" to "Mine", "shared" to "Shared with me"), show, Modifier.padding(horizontal = 12.dp, vertical = 4.dp)) { show = it }
            LoadView(load) { all ->
                val list = all.filter { when (show) { "mine" -> it.bool("mine"); "shared" -> !it.bool("mine"); else -> true } }
                if (list.isEmpty()) Empty("No playlists yet.", Ic.Playlist)
                LazyVerticalGrid(GridCells.Adaptive(200.dp), contentPadding = ListPadding, horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(list, key = { it.str("id") }) { p ->
                        PlaylistCard(p, onPlay = {
                            entry.task(context) { playPlaylist(app, nav, p.str("id"), app.shared.playlistPlay == "shuffle") }
                        }) { nav.go(Route.Playlist(p.str("id"))) }
                    }
                    item(span = { GridItemSpan(maxLineSpan) }) { MiniPlayerGap() }
                }
            }
        }
    }
    if (making) PlaylistEditDialog(null, onDismiss = { making = false }) { p -> load.reload(quiet = true); nav.go(Route.Playlist(p.str("id"))) }
}

/** Plays a playlist from the start (or shuffled): its first video's page, the rest as the queue. */
suspend fun playPlaylist(app: com.pmvnexus.app.NexusApp, nav: Nav, id: String, shuffle: Boolean, startId: String? = null) {
    val p = app.api.get("/api/playlists/${Api.enc(id)}")
    p.objs("items").forEach { app.playback.known[it.str("id")] = it }   // 4.6.0: titles for the queue
    var ids = p.objs("items").filter { it.isDone() }.map { it.str("id") }
    if (shuffle) ids = ids.shuffled()
    if (startId != null) ids = ids.dropWhile { it != startId }
    val first = ids.firstOrNull() ?: throw Exception("Nothing to play in this playlist")
    nav.go(Route.Video(first, queue = ids.drop(1), queueName = p.str("name").ifEmpty { "Playlist" }))
}

@Composable
fun PlaylistCard(p: JSONObject, onPlay: () -> Unit, onClick: () -> Unit) {
    val app = LocalApp.current
    Surface(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable(onClick = onClick), shape = MaterialTheme.shapes.medium,
        color = MaterialTheme.colorScheme.surface, border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
        Column {
            Box(Modifier.fillMaxWidth().aspectRatio(16f / 9f)) {
                val cover = p.obj("cover")
                val covers = p.strs("cover_ids")
                if (cover?.str("mode") == "image") Thumb(app.api.abs(cover.str("url")), Modifier.fillMaxSize())
                else if (cover?.str("mode") == "video" && cover.str("item_id").isNotEmpty()) Thumb(app.api.thumb(cover.str("item_id")), Modifier.fillMaxSize())
                else if (covers.size >= 4) Column(Modifier.fillMaxSize()) {
                    Row(Modifier.weight(1f)) { Thumb(app.api.thumb(covers[0]), Modifier.weight(1f).fillMaxSize()); Thumb(app.api.thumb(covers[1]), Modifier.weight(1f).fillMaxSize()) }
                    Row(Modifier.weight(1f)) { Thumb(app.api.thumb(covers[2]), Modifier.weight(1f).fillMaxSize()); Thumb(app.api.thumb(covers[3]), Modifier.weight(1f).fillMaxSize()) }
                } else Thumb(covers.firstOrNull()?.let { app.api.thumb(it) }, Modifier.fillMaxSize())
                Badge("${p.int("item_count")}", Modifier.align(Alignment.BottomEnd).padding(5.dp))
                if (p.str("kind") == "smart") Badge("Smart", Modifier.align(Alignment.TopStart).padding(5.dp))
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f).padding(10.dp)) {
                    Text((if (p.str("system") == "favorites") "♥ " else "") + p.str("name"), style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(listOfNotNull(if (p.bool("mine")) null else "by " + p.str("owner"), if (p.str("visibility") == "public") "shared" else "private",
                        p.num("total_seconds")?.let { Fmt.duration(it) }).joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                IconButton(onClick = onPlay) { Icon(Ic.Play, "Play") }
            }
        }
    }
}

@Composable
fun PlaylistScreen(id: String) {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val dialogs = remember { ItemDialogState() }
    val load = rememberLoad("playlist", id) { app.api.get("/api/playlists/${Api.enc(id)}") }
    OnLive(match = { c -> c == null || "playlists" in c || load.data?.objs("items")?.any { it.str("id") in c } == true }) { load.reload(quiet = true) }
    var editing by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    var adding by remember { mutableStateOf(false) }
    var reorder by remember { mutableStateOf(false) }
    val p = load.data
    val canEdit = p?.bool("can_edit") == true
    val manual = p?.str("kind") == "manual"
    fun saveOrder(ids: List<String>) = entry.task(context) { app.api.put("/api/playlists/${Api.enc(id)}/order", jo("item_ids" to ids)); load.reload(quiet = true) }
    Screen(
        title = p?.str("name") ?: "Playlist",
        subtitle = p?.let { "${it.int("item_count")} videos" + (it.num("total_seconds")?.let { s -> " · " + Fmt.duration(s) } ?: "") } ?: "",
        actions = {
            if (p != null) {
                IconButton(onClick = { entry.task(context) { playPlaylist(app, nav, id, false) } }) { Icon(Ic.Play, "Play") }
                IconButton(onClick = { entry.task(context) { playPlaylist(app, nav, id, true) } }) { Icon(Ic.Shuffle, "Shuffle") }
                OverflowMenu(buildList {
                    if (canEdit) add(MenuItem("Edit", Ic.Edit) { editing = true })
                    if (canEdit && manual) add(MenuItem("Add videos", Ic.Plus) { adding = true })
                    if (canEdit && manual) add(MenuItem(if (reorder) "Done reordering" else "Reorder", Ic.Drag) { reorder = !reorder })
                    if (p.str("kind") == "smart") add(MenuItem("Show in the library", Ic.Library) { nav.go(Route.Library(LibKeys.fromApi(p.obj("smart_query")), p.str("name"))) })
                    if (app.session.can("library.stream")) add(MenuItem("Download all to this device", Ic.Download) {
                        p.objs("items").filter { it.isDone() }.forEach { runCatching { app.downloads.start(com.pmvnexus.app.VideoItem.fromJson(it)) } }
                        context.toast("Downloading — see the notifications")
                    })
                    if (canEdit && p.str("system") != "favorites") add(MenuItem("Delete playlist", Ic.Trash, danger = true) { deleting = true })
                })
            }
        },
    ) { pad ->
        LoadView(load, Modifier.padding(pad).fillMaxSize()) { pl ->
            val items = pl.objs("items")
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(4.dp)) {
                if (pl.str("description").isNotEmpty()) item { Text(pl.str("description"), style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(bottom = 8.dp)) }
                if (pl.str("kind") == "smart") item { Hint("A smart playlist fills itself: " + LibKeys.describe(LibKeys.fromApi(pl.obj("smart_query"))).ifEmpty { "every video" }) }
                if (items.isEmpty()) item { Empty("This playlist is empty.", Ic.Playlist) }
                itemsIndexed(items, key = { _, v -> v.str("id") }) { i, v ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("${i + 1}", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.width(28.dp))
                        Box(Modifier.weight(1f)) {
                            VideoRow(v, thumbWidth = 120, menu = if (reorder) emptyList() else itemActions(v, dialogs) + if (canEdit && manual) listOf(MenuItem("Remove from this playlist", Ic.X) {
                                entry.task(context, "Removed from the playlist") { app.api.post("/api/playlists/${Api.enc(id)}/items/remove", jo("item_ids" to listOf(v.str("id")))); load.reload(quiet = true) }
                            }) else emptyList()) {
                                items.forEach { app.playback.known[it.str("id")] = it }
                                if (v.isDone()) nav.go(Route.Video(v.str("id"), queue = items.drop(i + 1).filter { it.isDone() }.map { it.str("id") }, queueName = pl.str("name").ifEmpty { "Playlist" }))
                            }
                        }
                        if (reorder) {
                            IconButton(enabled = i > 0, onClick = { val ids = items.map { it.str("id") }.toMutableList(); ids.add(i - 1, ids.removeAt(i)); saveOrder(ids) }) { Icon(Ic.ArrowUp, "Up") }
                            IconButton(enabled = i < items.lastIndex, onClick = { val ids = items.map { it.str("id") }.toMutableList(); ids.add(i + 1, ids.removeAt(i)); saveOrder(ids) }) { Icon(Ic.ArrowDown, "Down") }
                        }
                    }
                }
                item { MiniPlayerGap() }
            }
        }
    }
    ItemDialogHost(dialogs) { load.reload(quiet = true) }
    if (editing && p != null) PlaylistEditDialog(p, onDismiss = { editing = false }) { load.reload(quiet = true) }
    if (deleting && p != null) ConfirmDialog("Delete “${p.str("name")}”?", "The videos stay in the library.", confirm = "Delete", danger = true, onDismiss = { deleting = false }) {
        entry.task(context, "Playlist deleted") { app.api.delete("/api/playlists/${Api.enc(id)}"); nav.back() }
    }
    if (adding) AddToPlaylistSearch(id, onDismiss = { adding = false }) { load.reload(quiet = true) }
}

/** New / edit a playlist: name, description, private or shared; a smart one keeps its filter. */
@Composable
fun PlaylistEditDialog(p: JSONObject?, smartQuery: LibQuery? = null, onDismiss: () -> Unit, onSaved: (JSONObject) -> Unit) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var name by remember { mutableStateOf(p?.str("name").orEmpty()) }
    var description by remember { mutableStateOf(p?.str("description").orEmpty()) }
    var shared by remember { mutableStateOf(p?.str("visibility") == "public") }
    AlertDialog(onDismissRequest = onDismiss, title = { Text(if (p == null) (if (smartQuery != null) "New smart playlist" else "New playlist") else "Edit playlist") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Field(name, { name = it }, "Name", enabled = p?.str("system") != "favorites")
                Field(description, { description = it }, "Description", multiline = true, modifier = Modifier.fillMaxWidth().padding(top = 8.dp))
                SwitchRow("Shared with everyone", shared, hint = "Off: only you see it.") { shared = it }
                if (smartQuery != null) Hint("Fills itself with: " + LibKeys.describe(smartQuery).ifEmpty { "every video" })
            }
        },
        confirmButton = {
            TextButton(enabled = name.isNotBlank(), onClick = {
                val body = jo("name" to name.trim(), "description" to description, "visibility" to if (shared) "public" else "private")
                entry.task(context) {
                    val r = if (p != null) app.api.patch("/api/playlists/${Api.enc(p.str("id"))}", body)
                    else {
                        if (smartQuery != null) { body.put("kind", "smart"); body.put("smart_query", LibKeys.toApi(smartQuery)) } else body.put("kind", "manual")
                        app.api.post("/api/playlists", body)
                    }
                    onSaved(r)
                    onDismiss()
                }
            }) { Text("Save") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}

/** Find videos in the library and add them to a playlist. */
@Composable
private fun AddToPlaylistSearch(id: String, onDismiss: () -> Unit, onAdded: () -> Unit) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var q by remember { mutableStateOf("") }
    var found by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Add videos") },
        text = {
            Column {
                Field(q, { q = it }, "Search the library", onDone = {
                    entry.task(context) { found = app.api.get("/api/library", "search" to q.trim(), "statuses" to "done", "page_size" to 30).objs("items") }
                })
                LazyColumn(Modifier.padding(top = 8.dp)) {
                    itemsIndexed(found, key = { _, v -> v.str("id") }) { _, v ->
                        VideoRow(v, thumbWidth = 96) {
                            entry.task(context, "Added") { app.api.post("/api/playlists/${Api.enc(id)}/items", jo("item_ids" to listOf(v.str("id")))); onAdded() }
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Done") } })
}
