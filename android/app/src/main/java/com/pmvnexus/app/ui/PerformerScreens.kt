package com.pmvnexus.app.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.graphics.Color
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
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject

private val SITE_NAMES = mapOf("tpdb" to "ThePornDB", "stashdb" to "StashDB", "fansdb" to "FansDB", "pmvstash" to "PMVStash")

@Composable
fun PerformersScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val load = rememberLoad("performers") { app.api.get("/api/performers/browse").objs("performers") }
    OnLive(match = { c -> c == null || c.any { it == "performers" || it.startsWith("performer:") } }) { load.reload(quiet = true) }
    var q by keepState("q") { "" }
    var sort by keepState("sort") { "videos" }
    var dir by keepState("dir") { "desc" }
    var show by keepState("show") { "all" }
    var filters by keepState("filters") { mapOf<String, List<String>>() }
    var showFilters by remember { mutableStateOf(false) }
    var searching by remember { mutableStateOf(q.isNotEmpty()) }
    val grid = rememberLazyGridState()
    val all = load.data.orEmpty()
    fun matched(p: JSONObject) = if (p.has("matched")) p.bool("matched") else p.bool("linked")
    fun fav(p: JSONObject) = app.session.isFavorite(p.str("link")) || app.session.isFavorite(p.str("name"))
    val list = remember(all, q, sort, dir, show, filters, app.session.favorites) {
        val s = q.trim().lowercase()
        val rows = all.filter { p ->
            (when (show) { "matched" -> matched(p); "unmatched" -> !matched(p); "favorites" -> fav(p); else -> true }) &&
                (s.isEmpty() || p.str("name").lowercase().contains(s) || p.str("link").lowercase().contains(s)) &&
                filters.all { (k, vals) -> vals.isEmpty() || p.str(k) in vals }
        }
        val sign = if (dir == "asc") 1 else -1
        val cmp: Comparator<JSONObject> = when (sort) {
            "name" -> Comparator { a, b -> sign * a.str("name").compareTo(b.str("name"), true) }
            "favorites" -> Comparator { a, b -> (sign * (fav(a).compareTo(fav(b)))).takeIf { it != 0 } ?: (b.int("videos") - a.int("videos")) }
            else -> Comparator { a, b -> (sign * (a.int("videos") - b.int("videos"))).takeIf { it != 0 } ?: a.str("name").compareTo(b.str("name"), true) }
        }
        if (sort == "favorites") rows.sortedWith(cmp) else rows.sortedWith(compareByDescending<JSONObject> { matched(it) }.then(cmp))
    }
    val size = when (app.ui.performerGrid) { "s" -> 96.dp; "l" -> 170.dp; else -> 124.dp }
    Screen(
        title = if (searching) "" else "Performers",
        subtitle = if (searching) "" else "${list.size} of ${all.size}",
        actions = {
            if (searching) {
                OutlinedTextField(q, { q = it }, singleLine = true, placeholder = { Text("Find a performer…") }, modifier = Modifier.weight(1f))
                IconButton(onClick = { searching = false; q = "" }) { Icon(Ic.X, "Close search") }
            } else {
                IconButton(onClick = { searching = true }) { Icon(Ic.Search, "Search") }
                IconButton(onClick = { showFilters = true }) { Icon(Ic.Filter, "Filters") }
                OverflowMenu(listOf(
                    MenuItem("Most videos first") { sort = "videos"; dir = "desc" },
                    MenuItem("Fewest videos first") { sort = "videos"; dir = "asc" },
                    MenuItem("A to Z") { sort = "name"; dir = "asc" },
                    MenuItem("Z to A") { sort = "name"; dir = "desc" },
                    MenuItem("Favourites first") { sort = "favorites"; dir = "desc" },
                ) + if (app.session.can("performers.manage")) listOf(MenuItem("Match names now", Ic.Refresh) {
                    entry.task(context, "Matching performers — see Tasks") { app.api.post("/api/performers/match-now") }
                }) else emptyList())
            }
        },
    ) { pad ->
        Column(Modifier.padding(pad)) {
            Segments(listOf("all" to "Everyone", "matched" to "Matched", "unmatched" to "Not matched", "favorites" to "♥"), show,
                Modifier.padding(horizontal = 12.dp, vertical = 4.dp)) { show = it }
            LoadView(load) {
                if (list.isEmpty()) Empty("No one here.", Ic.User)
                LazyVerticalGrid(GridCells.Adaptive(size), state = grid, contentPadding = ListPadding,
                    horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    items(list, key = { it.str("name") + "|" + it.str("link") }) { p ->
                        PerformerTile(p, fav(p)) { nav.go(Route.Performer(p.str("link").ifEmpty { p.str("name") })) }
                    }
                    item(span = { GridItemSpan(maxLineSpan) }) { MiniPlayerGap() }
                }
            }
        }
    }
    if (showFilters) {
        val keys = listOf("gender_label" to "Gender", "nationality" to "Nationality", "ethnicity" to "Ethnicity", "hair" to "Hair", "eyes" to "Eyes", "cup" to "Cup size")
        var pick by remember { mutableStateOf("") }
        AlertDialog(onDismissRequest = { showFilters = false }, title = { Text("Filters") },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    keys.forEach { (k, label) ->
                        val opts = all.mapNotNull { it.str(k).takeIf { v -> v.isNotEmpty() } }.distinct()
                        if (opts.isNotEmpty()) ChoiceLikeRow(label, filters[k].orEmpty().joinToString(", ").ifEmpty { "Any" }) { pick = k }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { showFilters = false }) { Text("Done") } },
            dismissButton = { TextButton(onClick = { filters = emptyMap() }) { Text("Clear") } })
        if (pick.isNotEmpty()) {
            val k = pick
            MultiPickDialog(keys.first { it.first == k }.second, all.mapNotNull { it.str(k).takeIf { v -> v.isNotEmpty() } }.distinct().sorted(),
                filters[k].orEmpty(), onDismiss = { pick = "" }) { filters = filters + (k to it) }
        }
    }
}

@Composable
fun PerformerTile(p: JSONObject, fav: Boolean, onClick: () -> Unit) {
    val app = LocalApp.current
    val color = parseColor(app.shared.chipColor(p.str("gender", "unknown")))
    Column(Modifier.clip(MaterialTheme.shapes.medium).clickable(onClick = onClick)) {
        Box(Modifier.fillMaxWidth().aspectRatio(0.75f).clip(MaterialTheme.shapes.medium)) {
            val photo = p.str("photo")
            if (photo.isNotEmpty()) Thumb(app.api.abs(photo), Modifier.fillMaxSize())
            else Box(Modifier.fillMaxSize().background(color.copy(alpha = 0.18f)), contentAlignment = Alignment.Center) {
                Icon(Ic.User, null, Modifier.fillMaxWidth(0.5f).aspectRatio(1f), tint = color)
            }
            if (fav) Badge("♥", Modifier.align(Alignment.TopEnd).padding(4.dp), color = Color(0xCCEC4899))
            if (p.int("videos") > 0) Badge("${p.int("videos")}", Modifier.align(Alignment.BottomEnd).padding(4.dp))
        }
        Box(Modifier.fillMaxWidth().height(2.dp).background(color))
        Text(p.str("name"), style = MaterialTheme.typography.labelLarge, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 4.dp))
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun PerformerScreen(name: String) {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val dialogs = remember { ItemDialogState() }
    val prof = rememberLoad("profile", name) { app.api.get("/api/performers/profile", "name" to name) }
    val videos = rememberLoad("videos", name, prof.data?.objs("names")?.size) {
        val names = prof.data?.objs("names")?.map { it.str("name") }?.ifEmpty { null } ?: listOf(name)
        app.api.getQ("/api/library", names.map { "performers" to it } + listOf("statuses" to "done", "page_size" to 60, "sort_key" to "download_datetime", "sort_dir" to "desc"))
    }
    OnLive(match = { c -> c == null || c.any { it == "performers" || it.startsWith("performer:") } }) { prof.reload(quiet = true) }
    val d = prof.data
    val p = d?.obj("performer")
    val local = if (p == null) d?.obj("local") else null
    val owner = p ?: local
    val allNames = listOf(name, d.str("name")).plus(d?.objs("names")?.map { it.str("name") }.orEmpty()).filter { it.isNotEmpty() }.distinct()
    val favorite = allNames.any { app.session.isFavorite(it) }
    var addUrl by remember { mutableStateOf(false) }
    var genderPick by remember { mutableStateOf(false) }
    val pickImage = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        val oid = owner?.str("id").orEmpty()
        if (uri != null && oid.isNotEmpty()) entry.task(context, "Photo added") {
            val bytes = withContext(Dispatchers.IO) { context.contentResolver.openInputStream(uri)?.use { it.readBytes() } } ?: throw Exception("Can't read the picture")
            val type = context.contentResolver.getType(uri) ?: "image/jpeg"
            withContext(Dispatchers.IO) {
                val req = Request.Builder().url(app.api.url("/api/performers/${Api.enc(oid)}/photos/upload")).put(bytes.toRequestBody(type.toMediaTypeOrNull())).build()
                app.api.client.newCall(req).execute().use { r -> if (!r.isSuccessful) throw Exception("The server answered ${r.code}") }
            }
            prof.reload(quiet = true)
        }
    }
    Screen(
        title = d?.str("name")?.ifEmpty { name } ?: name,
        actions = {
            if (d != null) {
                IconButton(onClick = {
                    entry.task(context, if (favorite) "Not a favourite any more" else "Added to your favourites") {
                        app.api.post("/api/performers/favorites", jo("names" to allNames, "on" to !favorite))
                        allNames.forEach { app.session.setFavorite(it, !favorite) }
                    }
                }) { Icon(Ic.Heart, if (favorite) "Remove from favourites" else "Add to favourites", tint = if (favorite) Color(0xFFEC4899) else MaterialTheme.colorScheme.onSurface) }
                val manage = app.session.can("performers.manage")
                OverflowMenu(buildList {
                    add(MenuItem("All their videos in the library", Ic.Library) { nav.go(Route.Library(mapOf("performers" to allNames), d.str("name"))) })
                    if (app.session.can("radar.view")) add(MenuItem("Look on the Radar", Ic.Radar) {
                        entry.task(context) {
                            val who = allNames.firstOrNull { app.session.isFavorite(it) } ?: d.str("name")
                            val r = app.api.post("/api/radar/performer", jo("name" to who))
                            context.toast(if (r.int("videos") > 0) "${r.int("videos")} of their videos on the Radar (${r.int("new")} new)" else "Nothing of theirs on PMVHaven in the Radar's days", long = true)
                        }
                    })
                    if (manage && owner != null) {
                        add(MenuItem("Add a photo from the phone", Ic.Image) { pickImage.launch("image/*") })
                        add(MenuItem("Add a photo from a link", Ic.Link) { addUrl = true })
                    }
                    if (manage && p != null) add(MenuItem("Read the profile again", Ic.Refresh) {
                        entry.task(context, "Read again") { app.api.post("/api/performers/${Api.enc(p.str("id"))}/refresh"); prof.reload(quiet = true) }
                    })
                    if (manage && p == null) add(MenuItem("Set gender (badge colour)", Ic.Palette) { genderPick = true })
                    if (p != null && p.str("url").isNotEmpty()) add(MenuItem("Open on ThePornDB", Ic.External) {
                        runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(p.str("url")))) }
                    })
                })
            }
        },
    ) { pad ->
        val dd = d
        if (dd == null) { if (prof.error.isNotEmpty()) ErrorBox(prof.error, { prof.reload() }, Modifier.padding(pad)) else Loading(Modifier.padding(pad)); return@Screen }
        val vids = videos.data?.objs("items").orEmpty()
        LazyVerticalGrid(videoColumns(app.ui, false), Modifier.padding(pad).fillMaxSize(), contentPadding = ListPadding,
            horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item(span = { GridItemSpan(maxLineSpan) }) {
                Column {
                    val photos = owner?.strs("photos").orEmpty().ifEmpty { listOfNotNull(owner?.str("photo")?.takeIf { it.isNotEmpty() }) }
                    if (photos.isNotEmpty()) {
                        val pager = rememberPagerState { photos.size }
                        HorizontalPager(pager, Modifier.fillMaxWidth().height(360.dp)) { i ->
                            Thumb(app.api.abs(photos[i]), Modifier.fillMaxSize().clip(MaterialTheme.shapes.medium), contentScale = androidx.compose.ui.layout.ContentScale.Fit)
                        }
                        if (photos.size > 1) Hint("${pager.currentPage + 1} / ${photos.size} — swipe for more", Modifier.align(Alignment.CenterHorizontally))
                    }
                    val color = parseColor(app.shared.chipColor(app.session.gender(name)))
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                        Text(dd.str("name"), style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
                        Dot(color, 14.dp)
                    }
                    p?.str("disambiguation")?.takeIf { it.isNotEmpty() }?.let { Hint(it) }
                    val sites = dd.objs("sites").filter { it.str("status") == "linked" }.map { it.str("label") }
                    Hint(if (sites.isNotEmpty()) "Matched on " + sites.joinToString(", ") else when (dd.str("status")) {
                        "unchecked" -> "Not looked up yet"; "review" -> "Could be several people — pick one in Management → Maintenance → Performers"; else -> "Not matched on any profile site"
                    })
                    // facts
                    val e = owner?.obj("extras")
                    val facts = buildList {
                        owner?.num("age")?.let { add("Age" to it.toInt().toString()) }
                        listOf("birthday" to "Born", "deathday" to "Died", "birthplace" to "Birthplace", "nationality" to "Nationality", "ethnicity" to "Ethnicity",
                            "astrology" to "Star sign", "height" to "Height", "weight" to "Weight", "measurements" to "Measurements", "cupsize" to "Cup size",
                            "fake_boobs" to "Enhanced", "hair_colour" to "Hair", "eye_colour" to "Eyes", "tattoos" to "Tattoos", "piercings" to "Piercings")
                            .forEach { (k, label) ->
                                val v = e?.opt(k)
                                if (v != null && v != JSONObject.NULL && v.toString().isNotEmpty()) add(label to if (v is Boolean) (if (v) "Yes" else "No") else v.toString())
                            }
                        e?.str("career_start_year")?.takeIf { it.isNotEmpty() }?.let { add("Active" to it + "–" + (e.str("career_end_year").ifEmpty { "now" })) }
                    }
                    if (facts.isNotEmpty()) { SectionTitle("Details"); facts.forEach { (l, v) -> InfoRow(l, v) } }
                    val aliases = owner?.strs("aliases").orEmpty()
                    if (aliases.isNotEmpty()) { SectionTitle("Also known as"); Chips { aliases.forEach { Chip(it) } } }
                    val bio = owner?.str("bio").orEmpty()
                    if (bio.isNotEmpty()) {
                        var more by remember { mutableStateOf(false) }
                        SectionTitle("Bio")
                        Text(bio, style = MaterialTheme.typography.bodyMedium, maxLines = if (more) Int.MAX_VALUE else 6, overflow = TextOverflow.Ellipsis)
                        if (bio.length > 420) TextButton(onClick = { more = !more }) { Text(if (more) "Show less" else "Show more") }
                    }
                    val names = dd.objs("names")
                    if (names.size > 1 || names.any { !it.bool("main") }) {
                        SectionTitle("Names in your library")
                        names.forEach { n ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(n.str("name") + if (n.bool("main")) " (main)" else "", modifier = Modifier.weight(1f))
                                Text("${n.int("videos")} videos", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                if (!n.bool("main") && app.session.can("performers.manage") && p != null) TextButton(onClick = {
                                    entry.task(context, "“${n.str("name")}” split off") { app.api.post("/api/performers/split", jo("name" to n.str("name"))); prof.reload(quiet = true) }
                                }) { Text("Someone else") }
                            }
                        }
                    }
                    val links = (owner?.obj("links")?.let { o -> o.keys().asSequence().map { k -> k to o.str(k) }.toList() }.orEmpty() +
                        p?.objs("more_links").orEmpty().map { it.str("site").ifEmpty { it.str("url") } to it.str("url") } +
                        local?.objs("links").orEmpty().map { it.str("site").ifEmpty { it.str("url") } to it.str("url") }).filter { it.second.startsWith("http") }
                    if (links.isNotEmpty()) {
                        SectionTitle("Links")
                        Chips { links.forEach { (label, url) -> Chip(label.take(30), icon = Ic.External) { runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url))) } } } }
                    }
                    val similar = dd.objs("similar")
                    if (similar.isNotEmpty()) {
                        SectionTitle("Similar performers you have")
                        androidx.compose.foundation.lazy.LazyRow(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            items(similar.size) { i ->
                                val s = similar[i]
                                Box(Modifier.width(96.dp)) { PerformerTile(s, app.session.isFavorite(s.str("name"))) { nav.go(Route.Performer(s.str("name"))) } }
                            }
                        }
                    }
                    SectionTitle("Videos (${videos.data?.int("total") ?: vids.size})", trailing = {
                        TextButton(onClick = { nav.go(Route.Library(mapOf("performers" to allNames), dd.str("name"))) }) { Text("All in the library") }
                    })
                }
            }
            items(vids, key = { it.str("id") }) { v -> VideoCard(v, menu = itemActions(v, dialogs)) { nav.go(Route.Video(v.str("id"))) } }
            item(span = { GridItemSpan(maxLineSpan) }) { MiniPlayerGap() }
        }
    }
    ItemDialogHost(dialogs) { videos.reload(quiet = true) }
    if (addUrl) TextInputDialog("Add a photo from a link", label = "Picture address (https://…)", confirm = "Add", onDismiss = { addUrl = false }) { url ->
        val oid = owner?.str("id").orEmpty()
        if (url.isNotBlank() && oid.isNotEmpty()) entry.task(context, "Photo added") { app.api.post("/api/performers/${Api.enc(oid)}/photos/url", jo("url" to url.trim())); prof.reload(quiet = true) }
    }
    if (genderPick) ChoiceDialog("Gender (badge colour)", listOf("female" to "Female", "male" to "Male", "trans" to "Trans / non-binary"), app.session.gender(name),
        onDismiss = { genderPick = false }) { g ->
        entry.task(context) { app.api.post("/api/performers/gender", jo("name" to name, "gender" to g)); app.session.loadBadges(); prof.reload(quiet = true) }
    }
}

/** Unused: a small performer row for lists. */
@Composable
fun PerformerLine(name: String, onClick: () -> Unit) {
    Surface(Modifier.fillMaxWidth().clickable(onClick = onClick)) { Text(name, Modifier.padding(8.dp)) }
}
