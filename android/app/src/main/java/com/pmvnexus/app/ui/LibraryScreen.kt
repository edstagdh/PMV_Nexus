package com.pmvnexus.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.ja
import com.pmvnexus.app.jo
import com.pmvnexus.app.int
import com.pmvnexus.app.obj
import com.pmvnexus.app.objs
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

/** The library's filters and sort, as GET /api/library's parameters (name -> values). */
typealias LibQuery = Map<String, List<String>>

fun LibQuery.one(k: String): String = this[k]?.firstOrNull().orEmpty()
fun LibQuery.with(k: String, v: List<String>): LibQuery = if (v.isEmpty() || v.all { it.isEmpty() }) this - k else this + (k to v)
fun LibQuery.with(k: String, v: String?): LibQuery = if (v.isNullOrEmpty()) this - k else this + (k to listOf(v))

object LibKeys {
    val SORTS = listOf("download_datetime" to "Date added", "upload_date" to "Upload date", "title" to "Title", "creator" to "Creator",
        "ratings" to "Rating", "views" to "Views", "tech_duration" to "Length", "tech_filesize" to "File size",
        "tech_resolution" to "Resolution", "fav_performers" to "Favourite performers first", "random" to "Random")
    /** The web page's address keys (saved searches) to the API's. */
    val WEB = mapOf("q" to "search", "tag" to "tags", "performer" to "performers", "creator" to "creators", "codec" to "codecs",
        "match" to "match_all", "gone" to "gone", "stash" to "stash", "dsmin" to "min_duration", "dsmax" to "max_duration",
        "rating" to "min_rating", "x" to "exclude", "nomusic" to "no_music", "noperf" to "no_performers", "quality" to "qualities",
        "qmin" to "min_quality", "orient" to "orientation", "pcup" to "p_cups", "phair" to "p_hair", "peyes" to "p_eyes",
        "pamin" to "p_age_min", "pamax" to "p_age_max", "penh" to "p_enhanced", "pl" to "playlists", "sort" to "sort_key", "dir" to "sort_dir")
    private val BOOLS = setOf("match_all", "gone", "stash", "no_music", "no_performers", "p_enhanced")

    fun fromWeb(q: JSONObject?): LibQuery {
        val out = HashMap<String, List<String>>()
        q ?: return out
        for (k in q.keys()) {
            val api = WEB[k] ?: continue
            val vals = when (val v = q.opt(k)) { is JSONArray -> v.strs(); null -> emptyList(); else -> listOf(v.toString()) }
            out[api] = if (api in BOOLS) vals.map { if (it == "1" || it == "all" || it == "true") "true" else "false" } else vals
        }
        return out
    }

    fun toWeb(q: LibQuery): JSONObject {
        val o = JSONObject()
        val back = WEB.entries.associate { it.value to it.key }
        for ((k, v) in q) {
            val web = back[k] ?: continue
            if (v.isEmpty()) continue
            val vals = when (k) {
                "match_all" -> v.map { if (it == "true") "all" else "any" }
                in BOOLS -> v.map { if (it == "true") "1" else "0" }
                else -> v
            }
            if (k in listOf("tags", "performers", "creators", "codecs", "qualities", "p_cups", "p_hair", "p_eyes", "playlists")) o.put(web, ja(vals))
            else o.put(web, vals.first())
        }
        return o
    }

    /** A smart playlist's query (the API's parameters as JSON) to ours. */
    fun fromApi(q: JSONObject?): LibQuery {
        val out = HashMap<String, List<String>>()
        q ?: return out
        for (k in q.keys()) {
            val vals = when (val v = q.opt(k)) { is JSONArray -> v.strs(); null, JSONObject.NULL -> emptyList(); else -> listOf(v.toString()) }
            if (vals.isNotEmpty()) out[k] = vals
        }
        return out
    }

    fun toApi(q: LibQuery): JSONObject {
        val o = JSONObject()
        for ((k, v) in q) {
            if (v.isEmpty() || k in listOf("page", "page_size")) continue
            when {
                k in listOf("tags", "performers", "creators", "codecs", "statuses", "qualities", "p_cups", "p_hair", "p_eyes", "playlists") -> o.put(k, ja(v))
                k in BOOLS -> o.put(k, v.first() == "true")
                k in listOf("min_duration", "max_duration", "min_rating", "p_age_min", "p_age_max", "sort_seed") -> v.first().toDoubleOrNull()?.let { o.put(k, it) }
                else -> o.put(k, v.first())
            }
        }
        return o
    }

    /** How many filters are on (search and sort don't count). */
    fun count(q: LibQuery): Int = q.filterKeys { it !in setOf("search", "sort_key", "sort_dir", "sort_seed") }.values.sumOf { it.size }

    fun describe(q: LibQuery): String = buildList {
        q.one("search").takeIf { it.isNotEmpty() }?.let { add("“$it”") }
        for (k in listOf("performers", "tags", "creators", "codecs", "qualities")) q[k]?.takeIf { it.isNotEmpty() }?.let { add(it.joinToString(if (q.one("match_all") == "true") " + " else " / ")) }
        if (q.one("min_duration").isNotEmpty() || q.one("max_duration").isNotEmpty()) {
            val a = q.one("min_duration").toDoubleOrNull()?.div(60)?.toInt()
            val b = q.one("max_duration").toDoubleOrNull()?.div(60)?.toInt()
            add(if (a != null && b != null) "$a–$b min" else if (a != null) "$a+ min" else "up to $b min")
        }
        q.one("exclude").takeIf { it.isNotEmpty() }?.let { add("not $it") }
    }.joinToString(" · ")
}

@Composable
fun LibraryScreen(route: Route.Library) {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val tv = remember { isTv(context) }
    val prefs = app.ui
    var query by keepState("q") {
        var q: LibQuery = route.query
        if (q.one("sort_key").isEmpty()) q = q.with("sort_key", prefs.librarySort.ifEmpty { app.shared.defaultSort })
        if (q.one("sort_dir").isEmpty()) q = q.with("sort_dir", prefs.libraryDir.ifEmpty { app.shared.defaultDir })
        if (q.one("sort_key") == "random" && q.one("sort_seed").isEmpty()) q = q.with("sort_seed", (Math.random() * Int.MAX_VALUE).toInt().toString())
        q
    }
    val items = keep("items") { mutableStateListOf<JSONObject>() }
    var page by keepState("page") { 0 }
    var pages by keepState("pages") { 1 }
    var total by keepState("total") { -1 }
    var loading by keepState("loading") { false }
    var error by keepState("error") { "" }
    var searching by keepState("searching") { query.one("search").isNotEmpty() }
    var searchText by keepState("searchText") { query.one("search") }
    var showFilters by remember { mutableStateOf(false) }
    var showSort by remember { mutableStateOf(false) }
    var smartSave by remember { mutableStateOf(false) }
    var showSearchHelp by remember { mutableStateOf(false) }
    val picked = keep("picked") { mutableStateListOf<String>() }
    val dialogs = remember { ItemDialogState() }
    val grid = rememberLazyGridState()
    val scope = rememberCoroutineScope()

    // 4.5.0: downloaded videos only, as the web's library -- without it, videos still being added and the
    // records of copies merged into another video (Management -> Duplicates) showed up as half-empty cards
    fun base(): List<Pair<String, Any?>> =
        query.flatMap { (k, v) -> v.map { k to it } } + (if (query.containsKey("statuses")) emptyList() else listOf("statuses" to "done"))
    fun params(p: Int): List<Pair<String, Any?>> = base() + listOf("page" to p, "page_size" to prefs.pageSize)

    fun loadPage(p: Int, replace: Boolean = false) {
        if (loading && !replace) return
        loading = true
        entry.scope.launch {
            try {
                val r = app.api.getQ("/api/library", params(p))
                val got = r.objs("items")
                if (replace) items.clear()
                if (p == 1 && !replace) items.clear()
                val known = items.map { it.str("id") }.toHashSet()
                items.addAll(got.filter { it.str("id") !in known })
                page = r.int("page", p)
                pages = r.int("total_pages", 1)
                total = r.int("total", items.size)
                error = ""
            } catch (e: Exception) {
                error = errorText(e)
            } finally {
                loading = false
            }
        }
    }
    /** Every page loaded so far, again (a live update): keeps your place. */
    fun refreshLoaded() {
        if (loading) return
        loading = true
        entry.scope.launch {
            try {
                val size = (page.coerceAtLeast(1)) * prefs.pageSize
                val r = app.api.getQ("/api/library", base() + listOf("page" to 1, "page_size" to size.coerceAtMost(500)))
                items.clear(); items.addAll(r.objs("items"))
                total = r.int("total", items.size)
                pages = ((total + prefs.pageSize - 1) / prefs.pageSize).coerceAtLeast(1)
            } catch (_: Exception) {
            } finally { loading = false }
        }
    }

    LaunchedEffect(query) {
        if (entry.store["loadedFor"] != query) {
            entry.store["loadedFor"] = query
            page = 0
            loadPage(1, replace = true)
            grid.scrollToItem(0)
        }
    }
    OnLive(match = { changed -> changed == null || changed.any { id -> items.any { it.str("id") == id } } || changed.any { it.length < 20 && it == "library" } }) { refreshLoaded() }
    // the next page when the end comes into view
    LaunchedEffect(grid) {
        snapshotFlow { grid.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: 0 }.collect { last ->
            if (last >= items.size - 8 && page in 1 until pages && !loading) loadPage(page + 1)
        }
    }

    val selecting = picked.isNotEmpty()
    fun toggle(id: String) { if (id in picked) picked.remove(id) else picked.add(id) }
    val filterN = LibKeys.count(query)
    val title = route.title.ifEmpty { "Library" }

    Screen(
        title = if (searching) "" else title,
        subtitle = if (searching) "" else listOfNotNull(if (total >= 0) "${Fmt.number(total.toDouble())} videos" else null,
            LibKeys.describe(query - "search").takeIf { it.isNotEmpty() }).joinToString(" · "),
        // 4.5.0: the search box takes the title's place (it covered the menu button as one of the actions)
        titleContent = if (searching) { {
            SearchBox(searchText, { searchText = it }, onSearch = { query = query.with("search", searchText.trim()) },
                onHelp = { showSearchHelp = true })
        } } else null,
        actions = {
            if (searching) {
                IconButton(onClick = { searching = false; searchText = ""; query = query - "search" }) { Icon(Ic.X, "Close search") }
            } else {
                IconButton(onClick = { searching = true }) { Icon(Ic.Search, "Search") }
                IconButton(onClick = { showFilters = true }) {
                    androidx.compose.material3.BadgedBox(badge = { if (filterN > 0) androidx.compose.material3.Badge { Text("$filterN") } }) { Icon(Ic.Filter, "Filters") }
                }
                IconButton(onClick = { showSort = true }) { Icon(if (query.one("sort_dir") == "asc") Ic.SortAsc else Ic.SortDesc, "Sort") }
                OverflowMenu(listOf(
                    MenuItem(if (prefs.libraryView == "grid") "Show as a list" else "Show as a grid", if (prefs.libraryView == "grid") Ic.List else Ic.Grid) {
                        prefs.libraryView = if (prefs.libraryView == "grid") "list" else "grid"
                    },
                    MenuItem("Pick videos", Ic.Check) { items.firstOrNull()?.let { picked.add(it.str("id")) } },
                    MenuItem("Shuffle", Ic.Shuffle) { query = query.with("sort_key", "random").with("sort_seed", (Math.random() * Int.MAX_VALUE).toInt().toString()) },
                    MenuItem("Refresh", Ic.Refresh) { loadPage(1, replace = true) },
                    MenuItem("Save as a smart playlist", Ic.Playlist) { smartSave = true },
                ))
            }
        },
        bottom = {
            if (selecting) {
                val s = app.session
                SelectionBar(picked.size, onClear = { picked.clear() }, onAll = { items.forEach { if (it.str("id") !in picked) picked.add(it.str("id")) } }, actions = buildList {
                    add(MenuItem("Add to playlist…", Ic.Playlist) { dialogs.open("playlist", null, picked.toList()) })
                    if (s.can("videos.edit")) add(MenuItem("Edit tags, performers, music…", Ic.Tag) { dialogs.open("bulkedit", null, picked.toList()) })
                    if (s.can("videos.maintain")) {
                        add(MenuItem("Repair / update", Ic.Wrench) { entry.task(context) { val r = app.api.post("/api/bulk/repair", jo("ids" to picked.toList())); context.toast("Queued ${r.int("queued")}") } })
                        if (s.featureOn("reencode")) add(MenuItem("Re-encode…", Ic.Cpu) { dialogs.open("reencode", null, picked.toList()) })
                    }
                    if (s.can("songs.manage")) add(MenuItem("Find songs", Ic.Music) { entry.task(context) { val r = app.api.post("/api/bulk/songs", jo("ids" to picked.toList())); context.toast("Queued ${r.int("queued")}") } })
                    if (s.can("videos.edit")) add(MenuItem("Redo frames", Ic.Image) { entry.task(context) { val r = app.api.post("/api/bulk/frames", jo("ids" to picked.toList())); context.toast("Queued ${r.int("queued")}") } })
                    if (s.can("performers.manage") && s.summary?.optBoolean("faces") == true) add(MenuItem("Find faces", Ic.Face) { entry.task(context) { val r = app.api.post("/api/bulk/faces", jo("ids" to picked.toList())); context.toast("Queued ${r.int("queued")}") } })
                    if (s.can("library.stream")) add(MenuItem("Download to this device", Ic.Download) {
                        items.filter { it.str("id") in picked && it.isDone() }.forEach { v -> runCatching { app.downloads.start(com.pmvnexus.app.VideoItem.fromJson(v)) } }
                        context.toast("Downloading ${picked.size} videos")
                    })
                })
            }
        },
    ) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            if (error.isNotEmpty() && items.isEmpty()) ErrorBox(error, onRetry = { loadPage(1, replace = true) })
            else if (items.isEmpty() && loading) Loading()
            else if (items.isEmpty()) Empty(if (filterN > 0 || query.one("search").isNotEmpty()) "Nothing matches." else "No videos yet.", Ic.Library) {
                if (filterN > 0 || query.one("search").isNotEmpty()) GhostButton("Clear filters") { query = query.filterKeys { it.startsWith("sort") } }
                else if (app.session.can("videos.add")) PrimaryButton("Add videos", icon = Ic.Plus) { nav.go(Route.Add) }
            }
            else {
                val columns = if (prefs.libraryView == "list") androidx.compose.foundation.lazy.grid.GridCells.Fixed(1) else videoColumns(prefs, tv)
                LazyVerticalGrid(columns = columns, state = grid, contentPadding = ListPadding,
                    horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxSize()) {
                    items(items, key = { it.str("id") }) { v ->
                        val id = v.str("id")
                        val open = { if (selecting) toggle(id) else if (v.isDone()) nav.go(Route.Video(id)) else dialogs.open("status", v) }
                        if (prefs.libraryView == "list") VideoRow(v, selected = id in picked, selecting = selecting, menu = itemActions(v, dialogs), onLongClick = { toggle(id) }, onClick = open)
                        else VideoCard(v, selected = id in picked, selecting = selecting, menu = itemActions(v, dialogs), onLongClick = { toggle(id) }, onClick = open)
                    }
                    if (loading) item(span = { GridItemSpan(maxLineSpan) }) { Loading(Modifier.fillMaxWidth().padding(16.dp)) }
                }
            }
        }
    }
    ItemDialogHost(dialogs) { refreshLoaded() }
    if (dialogs.kind == "status") dialogs.item?.let { v ->
        AlertDialog(onDismissRequest = { dialogs.close() }, title = { Text(v.title()) },
            text = { Column { Text(v.workStatus()?.first ?: v.str("status")); if (v.str("error").isNotEmpty()) Hint(v.str("error")) } },
            confirmButton = {
                Row {
                    if (v.str("status") == "failed" && app.session.can("videos.add")) TextButton(onClick = {
                        entry.task(context, "Retrying") { app.api.post("/api/library/${com.pmvnexus.app.Api.enc(v.str("id"))}/retry") }; dialogs.close()
                    }) { Text("Retry") }
                    TextButton(onClick = { dialogs.close() }) { Text("Close") }
                }
            })
    }
    if (showSearchHelp) SearchHelpDialog(onDismiss = { showSearchHelp = false }) { q -> searchText = q; query = query.with("search", q) }
    if (smartSave) PlaylistEditDialog(null, smartQuery = query - "page", onDismiss = { smartSave = false }) { pl -> smartSave = false; context.toast("Saved: " + pl.str("name")) }
    if (showSort) SortDialog(query, onDismiss = { showSort = false }) { k, dir ->
        var q = query.with("sort_key", k).with("sort_dir", dir)
        q = if (k == "random") q.with("sort_seed", (Math.random() * Int.MAX_VALUE).toInt().toString()) else q - "sort_seed"
        query = q
    }
    if (showFilters) FilterSheet(query, onDismiss = { showFilters = false }) { query = it }
}

@Composable
private fun SortDialog(query: LibQuery, onDismiss: () -> Unit, onPick: (String, String) -> Unit) {
    var dir by remember { mutableStateOf(query.one("sort_dir").ifEmpty { "desc" }) }
    val key = query.one("sort_key").ifEmpty { "download_datetime" }
    // 4.5.0: two equal halves with short words that suit the sort (they were squeezed into uneven, cut-off segments)
    val (descLabel, ascLabel) = when (key) {
        "download_datetime", "upload_date" -> "Newest first" to "Oldest first"
        "title", "creator" -> "Z → A" to "A → Z"
        "tech_duration" -> "Longest first" to "Shortest first"
        "tech_filesize" -> "Biggest first" to "Smallest first"
        else -> "Highest first" to "Lowest first"
    }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Sort by") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Row(Modifier.fillMaxWidth().padding(bottom = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf(Triple("desc", descLabel, Ic.SortDesc), Triple("asc", ascLabel, Ic.SortAsc)).forEach { (d, label, icon) ->
                        val on = dir == d
                        androidx.compose.material3.Surface(onClick = { dir = d; if (key != "random") onPick(key, d) }, modifier = Modifier.weight(1f), shape = MaterialTheme.shapes.small,
                            color = if (on) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceVariant,
                            contentColor = if (on) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurfaceVariant) {
                            Row(Modifier.padding(horizontal = 10.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.Center) {
                                Icon(icon, null, Modifier.size(18.dp))
                                Text(label, style = MaterialTheme.typography.labelLarge, maxLines = 1, softWrap = false,
                                    overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis, modifier = Modifier.padding(start = 6.dp))
                            }
                        }
                    }
                }
                Hint("The direction changes the current sort at once; tap another sort to switch to it.")
                LibKeys.SORTS.forEach { (k, label) ->
                    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable { onPick(k, dir); onDismiss() }.padding(vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        androidx.compose.material3.RadioButton(selected = query.one("sort_key") == k, onClick = null)
                        Text(label, modifier = Modifier.padding(start = 8.dp))
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Close") } })
}

/** Pick several of many (tags, performers...), with a search. */
@Composable
fun MultiPickDialog(title: String, options: List<String>, selected: List<String>, onDismiss: () -> Unit, onDone: (List<String>) -> Unit) {
    var q by remember { mutableStateOf("") }
    val chosen = remember { mutableStateListOf<String>().also { it.addAll(selected) } }
    val shown = remember(q, options) {
        val f = q.trim().lowercase()
        (if (f.isEmpty()) options else options.filter { it.lowercase().contains(f) }).take(400)
    }
    AlertDialog(onDismissRequest = onDismiss, title = { Text(title) },
        text = {
            Column {
                OutlinedTextField(q, { q = it }, singleLine = true, placeholder = { Text("Find…") }, modifier = Modifier.fillMaxWidth())
                if (chosen.isNotEmpty()) Text("${chosen.size} picked", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(top = 6.dp))
                LazyColumn(Modifier.heightIn(max = 380.dp)) {
                    items(shown, key = { it }) { o ->
                        Row(Modifier.fillMaxWidth().clickable { if (o in chosen) chosen.remove(o) else chosen.add(o) }.padding(vertical = 2.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(checked = o in chosen, onCheckedChange = null)
                            Text(o, modifier = Modifier.padding(start = 6.dp))
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { onDone(chosen.toList()); onDismiss() }) { Text("Done") } },
        dismissButton = { TextButton(onClick = { chosen.clear() }) { Text("Clear") } })
}

/** The library's Filters (the web's FilterPanel), saved searches on top. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FilterSheet(query: LibQuery, onDismiss: () -> Unit, onApply: (LibQuery) -> Unit) {
    val app = LocalApp.current
    val scope = rememberCoroutineScope()
    var q by remember { mutableStateOf(query) }
    var pick by remember { mutableStateOf("") }
    var saveName by remember { mutableStateOf(false) }
    val facets = app.session.summary?.obj("facets")
    val perf = rememberLoad("perfFilters") { app.api.get("/api/library/performer-filters") }
    val playlists = rememberLoad("plNames") { app.api.get("/api/playlists/names").objs("playlists") }
    ModalBottomSheet(onDismissRequest = { onApply(q); onDismiss() }) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 32.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Filters", style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
                TextButton(onClick = { q = q.filterKeys { it.startsWith("sort") || it == "search" } }) { Text("Clear") }
                TextButton(onClick = { onApply(q); onDismiss() }) { Text("Show") }
            }
            val saved = app.shared.savedSearches
            SectionTitle("Saved searches", trailing = { TextButton(onClick = { saveName = true }) { Text("Save this one") } })
            if (saved.isEmpty()) Hint("Save the filters you use often; they're on your account (the web pages have them too).")
            Chips {
                saved.forEachIndexed { i, s ->
                    Chip(s.str("name"), icon = Ic.Bookmark, onLongClick = {
                        scope.launch { app.shared.set("savedSearches", ja(saved.filterIndexed { j, _ -> j != i })) }
                    }) { q = LibKeys.fromWeb(s.obj("query")); onApply(q); onDismiss() }
                }
            }
            if (saved.isNotEmpty()) Hint("Long-press one to delete it.")

            SectionTitle("Who and what")
            listOf("performers" to "Performers", "tags" to "Tags", "creators" to "Creators", "codecs" to "Codecs", "statuses" to "Status").forEach { (k, label) ->
                val v = q[k].orEmpty()
                ChoiceLikeRow(label, if (v.isEmpty()) "Any" else v.joinToString(", ")) { pick = k }
            }
            SwitchRow("Every pick must match", q.one("match_all") == "true", hint = "Off: any of them.") { q = q.with("match_all", if (it) "true" else null) }
            Field(q.one("exclude"), { q = q.with("exclude", it) }, "Leave out (words, tag:x, title:x)", supporting = "Space between words")
            SwitchRow("Without music", q.one("no_music") == "true") { q = q.with("no_music", if (it) "true" else null) }
            SwitchRow("Without performers", q.one("no_performers") == "true") { q = q.with("no_performers", if (it) "true" else null) }

            SectionTitle("Length and quality")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Field(q.one("min_duration").toDoubleOrNull()?.div(60)?.toInt()?.toString().orEmpty(), { t -> q = q.with("min_duration", t.toIntOrNull()?.times(60)?.toString()) },
                    "From (min)", modifier = Modifier.weight(1f), keyboard = KeyboardType.Number)
                Field(q.one("max_duration").toDoubleOrNull()?.div(60)?.toInt()?.toString().orEmpty(), { t -> q = q.with("max_duration", t.toIntOrNull()?.times(60)?.toString()) },
                    "To (min)", modifier = Modifier.weight(1f), keyboard = KeyboardType.Number)
            }
            val qualities = listOf("8K", "UHD", "QHD", "FHD", "HD", "SD", "LD")
            Text("Quality", style = MaterialTheme.typography.labelLarge, modifier = Modifier.padding(top = 8.dp))
            Chips(Modifier.padding(vertical = 6.dp)) {
                qualities.forEach { ql -> val on = ql in q["qualities"].orEmpty(); Chip(ql, selected = on, color = MaterialTheme.colorScheme.primary) {
                    q = q.with("qualities", if (on) q["qualities"].orEmpty() - ql else q["qualities"].orEmpty() + ql) } }
            }
            ChoiceRow("At least", q.one("min_quality").ifEmpty { "" }, listOf("" to "Any") + qualities.map { it to it }) { q = q.with("min_quality", it) }
            ChoiceRow("Shape", q.one("orientation"), listOf("" to "Any", "landscape" to "Landscape", "portrait" to "Portrait", "square" to "Square")) { q = q.with("orientation", it) }
            SliderRow("Rating at least", q.one("min_rating").toFloatOrNull() ?: 0f, 0f..100f, format = { if (it <= 0f) "Any" else "${it.toInt()} %" }) {
                q = q.with("min_rating", if (it <= 0f) null else it.toInt().toString())
            }

            SectionTitle("Where it's from")
            ChoiceRow("Removed from the site (💀)", q.one("gone"), listOf("" to "Either", "true" to "Only removed", "false" to "Not removed")) { q = q.with("gone", it) }
            ChoiceRow("On PMVStash", q.one("stash"), listOf("" to "Either", "true" to "Matched", "false" to "Not matched")) { q = q.with("stash", it) }
            val pls = playlists.data.orEmpty()
            if (pls.isNotEmpty()) ChoiceLikeRow("In playlist", q["playlists"].orEmpty().mapNotNull { id -> pls.firstOrNull { it.str("id") == id }?.str("name") }.joinToString(", ").ifEmpty { "Any" }) { pick = "playlists" }

            val pf = perf.data
            if (pf != null && pf.int("known") > 0) {
                SectionTitle("Performer details")
                listOf("p_cups" to "Cup size", "p_hair" to "Hair", "p_eyes" to "Eyes").forEach { (k, label) ->
                    ChoiceLikeRow(label, q[k].orEmpty().joinToString(", ").ifEmpty { "Any" }) { pick = k }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Field(q.one("p_age_min"), { q = q.with("p_age_min", it.filter { c -> c.isDigit() }) }, "Age from", modifier = Modifier.weight(1f), keyboard = KeyboardType.Number)
                    Field(q.one("p_age_max"), { q = q.with("p_age_max", it.filter { c -> c.isDigit() }) }, "Age to", modifier = Modifier.weight(1f), keyboard = KeyboardType.Number)
                }
                if (pf.optBoolean("enhanced")) ChoiceRow("Enhanced", q.one("p_enhanced"), listOf("" to "Either", "true" to "Yes", "false" to "No")) { q = q.with("p_enhanced", it) }
            }
        }
    }
    if (pick.isNotEmpty()) {
        val pf = perf.data
        val (title, options) = when (pick) {
            "performers" -> "Performers" to facets.strs("performers")
            "tags" -> "Tags" to facets.strs("tags")
            "creators" -> "Creators" to facets.strs("creators")
            "codecs" -> "Codecs" to facets.strs("codecs")
            "statuses" -> "Status" to facets.strs("statuses")
            "p_cups" -> "Cup size" to pf.strs("cups")
            "p_hair" -> "Hair" to pf.strs("hair")
            "p_eyes" -> "Eyes" to pf.strs("eyes")
            else -> "In playlist" to playlists.data.orEmpty().map { it.str("name") }
        }
        val key = pick
        if (key == "playlists") {
            val pls = playlists.data.orEmpty()
            MultiPickDialog(title, options, q["playlists"].orEmpty().mapNotNull { id -> pls.firstOrNull { it.str("id") == id }?.str("name") }, onDismiss = { pick = "" }) { names ->
                q = q.with("playlists", names.mapNotNull { n -> pls.firstOrNull { it.str("name") == n }?.str("id") })
            }
        } else MultiPickDialog(title, options, q[key].orEmpty(), onDismiss = { pick = "" }) { q = q.with(key, it) }
    }
    if (saveName) TextInputDialog("Save this search", label = "Name", onDismiss = { saveName = false }) { name ->
        if (name.isNotBlank()) scope.launch {
            val list = app.shared.savedSearches.filter { it.str("name") != name.trim() } + jo("name" to name.trim().take(80), "query" to LibKeys.toWeb(q))
            app.shared.set("savedSearches", ja(list.takeLast(50)))
        }
    }
}

/** A row that opens a picker (looks like ChoiceRow). */
@Composable
fun ChoiceLikeRow(label: String, value: String, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable(onClick = onClick).padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
        Text(value, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.primary, maxLines = 2,
            modifier = Modifier.padding(start = 12.dp).fillMaxWidth(0.55f), textAlign = androidx.compose.ui.text.style.TextAlign.End)
    }
}

/** Unused padding helper kept for grids inside other pages. */
val NoPadding = PaddingValues(0.dp)
@Composable
private fun Spinner() = CircularProgressIndicator()


/** 4.5.0: the library's search box: the web's hint as its placeholder, "?" for the search tips. */
@Composable
fun SearchBox(text: String, onText: (String) -> Unit, onSearch: () -> Unit, onHelp: () -> Unit) {
    val focus = remember { androidx.compose.ui.focus.FocusRequester() }
    LaunchedEffect(Unit) { if (text.isEmpty()) runCatching { focus.requestFocus() } }   // just opened: type straight away
    OutlinedTextField(text, onText, singleLine = true,
        placeholder = { Text("Search… (try performer:, tag:, creator:, title:)", maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis) },
        trailingIcon = { IconButton(onClick = onHelp) { Icon(Ic.Help, "Search tips") } },
        textStyle = MaterialTheme.typography.bodyMedium,
        modifier = Modifier.fillMaxWidth().padding(end = 4.dp).focusRequester(focus),
        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(imeAction = androidx.compose.ui.text.input.ImeAction.Search),
        keyboardActions = androidx.compose.foundation.text.KeyboardActions(onSearch = { onSearch() }))
}

private val SEARCH_EXAMPLES = listOf(
    "sunset" to "Anywhere: title, creator, description, tags, performers, music",
    "alyx star natasha" to "Every word, in any order",
    "\"golden hour\"" to "Quotes: these words together, as written",
    "title:sunset" to "Only in titles",
    "creator:rhythmix" to "Only the creator's name",
    "performer:ava" to "Performers (also model:)",
    "tag:pmv" to "Tags",
    "tag:avc" to "Tags containing \"avc\" anywhere",
    "tag:4k*" to "Tags starting with 4k (* = any letters)",
    "music:remix" to "Music credits",
    "codec:hevc" to "Codec, any version (codec:av1*, codec:*l5.1*)",
    "description:tracklist" to "Descriptions (also desc:)",
)

/** The web's search tips (SearchHelp.vue): tap an example to search for it. */
@Composable
fun SearchHelpDialog(onDismiss: () -> Unit, onPick: (String) -> Unit) {
    androidx.compose.material3.AlertDialog(onDismissRequest = onDismiss, title = { Text("Search tips") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Hint("Finds videos with every word you type, in any order; matches parts of words and ignores case (avc finds “AVC”, “H264-AVC”…). * stands for any letters within one tag or name. Start with a field name and a colon to search just that field.")
                SEARCH_EXAMPLES.forEach { (q, what) ->
                    Column(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable { onPick(q); onDismiss() }.padding(vertical = 6.dp)) {
                        Text(q, fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace, color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.bodyMedium)
                        Text(what, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                Hint("Filters (tags, performers, length, quality…) are under the filter button.")
            }
        },
        confirmButton = { androidx.compose.material3.TextButton(onClick = onDismiss) { Text("Close") } })
}
