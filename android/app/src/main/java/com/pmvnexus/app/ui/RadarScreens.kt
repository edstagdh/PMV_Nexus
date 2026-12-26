package com.pmvnexus.app.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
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
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.Api
import com.pmvnexus.app.bool
import com.pmvnexus.app.copy
import com.pmvnexus.app.dbl
import com.pmvnexus.app.int
import com.pmvnexus.app.ja
import com.pmvnexus.app.jo
import com.pmvnexus.app.num
import com.pmvnexus.app.obj
import com.pmvnexus.app.objs
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import kotlinx.coroutines.delay
import org.json.JSONArray
import org.json.JSONObject

/** 4.4.0: a Radar rule's colour (backend radar.py RULE_COLORS; "" = amber), as on the web (lib/radarColors.js). */
val RULE_COLORS = linkedMapOf("amber" to Color(0xFFFBBF24), "rose" to Color(0xFFFB7185), "sky" to Color(0xFF38BDF8), "violet" to Color(0xFFA78BFA),
    "lime" to Color(0xFFA3E635), "teal" to Color(0xFF2DD4BF), "orange" to Color(0xFFFB923C), "pink" to Color(0xFFF472B6), "red" to Color(0xFFF87171), "indigo" to Color(0xFF818CF8))
fun ruleColor(key: String): Color = RULE_COLORS[key] ?: RULE_COLORS.getValue("amber")

/** The Radar's colour schemes (My Settings -> Radar on the web, shared). */
private val RADAR_ACCENT = mapOf("teal" to Color(0xFF2DD4BF), "violet" to Color(0xFFA78BFA), "lime" to Color(0xFFA3E635), "ocean" to Color(0xFF38BDF8))

private val RADAR_SORTS = listOf("newest" to "Newest first", "oldest" to "Oldest first", "found" to "Found most recently", "views" to "Most viewed",
    "likes" to "Most liked", "rating" to "Best rated", "longest" to "Longest first", "shortest" to "Shortest first", "title" to "Title A–Z", "uploader" to "Uploader A–Z")
private val REASONS = listOf("duplicate" to "Duplicate", "not_pmv" to "Not a PMV", "not_interested" to "Not interested")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RadarScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var showHidden by keepState("hidden") { false }
    val load = rememberLoad("radar", showHidden) { app.api.get("/api/radar", "hidden" to if (showHidden) 1 else null) }
    OnLive(match = { c -> c == null || "radar" in c || load.data?.objs("videos")?.any { it.str("id") in c } == true }) { load.reload(quiet = true) }
    val scanning = load.data?.let { d -> d.objs("scanning").isNotEmpty() || d.obj("job")?.bool("running") == true } == true
    LaunchedEffect(scanning) { while (scanning) { delay(3000); load.reload(quiet = true) } }
    var chip by keepState("chip") { "" }
    var q by keepState("q") { "" }
    var sort by keepState("sort") { app.shared.radarSort }
    var filters by keepState("f") { RadarFilters() }
    var showFilters by remember { mutableStateOf(false) }
    var open by remember { mutableStateOf<JSONObject?>(null) }
    var hideFor by remember { mutableStateOf<JSONObject?>(null) }
    val accent = RADAR_ACCENT[app.shared.ui.str("radarTheme", "teal")] ?: RADAR_ACCENT.getValue("teal")

    fun add(v: JSONObject) = entry.task(context) {
        val r = app.api.post("/api/radar/${Api.enc(v.str("id"))}/add")
        context.toast(if (r.str("outcome") == "exists") "It's already in your library" else "Added — it's downloading (see Tasks)")
        load.reload(quiet = true)
    }
    fun hide(v: JSONObject, on: Boolean, reason: String?) = entry.task(context, if (on) "Hidden" else "Shown again") {
        app.api.post("/api/radar/${Api.enc(v.str("id"))}/hide", jo("on" to on, "reason" to reason))
        load.reload(quiet = true)
    }

    Screen(
        title = "Radar",
        subtitle = load.data?.let { d -> if (scanning) "Looking…" else d.obj("job")?.num("next_run_at")?.let { "next look " + Fmt.dateTime(it) } ?: "" } ?: "",
        actions = {
            IconButton(onClick = { nav.go(Route.RadarWatch) }) { Icon(Ic.Settings, "What I watch") }
            IconButton(onClick = { showFilters = true }) { Icon(Ic.Filter, "Filters") }
            OverflowMenu(buildList {
                RADAR_SORTS.forEach { (k, label) -> add(MenuItem((if (sort == k) "✓ " else "") + label) { sort = k; entry.task(context) { app.shared.set("radarSort", k) } }) }
                add(MenuItem(if (showHidden) "Hide the hidden ones" else "Show hidden", Ic.Eye) { showHidden = !showHidden })
                if (app.session.can("settings.manage")) add(MenuItem("Look now", Ic.Radar) {
                    entry.task(context, "Looking for new videos — see Tasks") { app.api.post("/api/radar/run"); load.reload(quiet = true) }
                })
            })
        },
    ) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            LoadView(load) { d ->
                val settings = d.obj("settings")
                when {
                    settings?.bool("enabled", true) == false -> Empty("The Radar is switched off." + if (app.session.isAdmin) " Turn it on in Server Settings → Radar." else "", Ic.Radar)
                    !(if (d.has("watching")) d.bool("watching") else d.int("favourites") > 0) -> Empty("Pick favourite performers (♥ on a performer's page), or watch tags, uploaders or creators: What I watch.", Ic.Heart) {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            PrimaryButton("What I watch") { nav.go(Route.RadarWatch) }
                            GhostButton("Performers") { nav.go(Route.Performers) }
                        }
                    }
                    else -> RadarList(d, chip, { chip = it }, q, { q = it }, sort, filters, accent, onOpen = { open = it }, onAdd = ::add,
                        onHide = { v -> if (v.bool("hidden")) hide(v, false, null) else hideFor = v })
                }
            }
        }
    }
    if (showFilters) RadarFilterDialog(filters, load.data?.objs("videos").orEmpty(), onDismiss = { showFilters = false }) { filters = it }
    open?.let { v -> RadarSheet(v, accent, onDismiss = { open = null }, onAdd = { add(v) }, onHide = { if (v.bool("hidden")) hide(v, false, null) else hideFor = v }) }
    hideFor?.let { v ->
        var other by remember { mutableStateOf("") }
        AlertDialog(onDismissRequest = { hideFor = null }, title = { Text("Hide it, because…") },
            text = {
                Column {
                    REASONS.forEach { (k, label) -> TextButton(onClick = { hide(v, true, k); hideFor = null }) { Text(label) } }
                    Field(other, { other = it.take(100) }, "Another reason")
                }
            },
            confirmButton = { TextButton(onClick = { hide(v, true, other.trim().ifEmpty { null }); hideFor = null }) { Text(if (other.isBlank()) "Just hide it" else "Hide") } },
            dismissButton = { TextButton(onClick = { hideFor = null }) { Text("Cancel") } })
    }
}

data class RadarFilters(val uploaders: List<String> = emptyList(), val tags: List<String> = emptyList(), val minMin: String = "", val maxMin: String = "",
                        val quality: Int = 0, val within: Int = 0, val state: String = "", val named: Boolean = false, val minRating: Int = 0) {
    val count get() = listOf(uploaders.isNotEmpty(), tags.isNotEmpty(), minMin.isNotEmpty(), maxMin.isNotEmpty(), quality > 0, within > 0, state.isNotEmpty(), named, minRating > 0).count { it }
}

private fun fold(s: String) = java.text.Normalizer.normalize(s, java.text.Normalizer.Form.NFD).replace(Regex("\\p{M}"), "").lowercase()
private fun fresh(v: JSONObject) = v.dbl("found_at") > 0 && System.currentTimeMillis() / 1000.0 - v.dbl("found_at") < 86400

@Composable
private fun RadarList(d: JSONObject, chip: String, setChip: (String) -> Unit, q: String, setQ: (String) -> Unit, sort: String, f: RadarFilters, accent: Color,
                      onOpen: (JSONObject) -> Unit, onAdd: (JSONObject) -> Unit, onHide: (JSONObject) -> Unit) {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val all = d.objs("videos")
    val videos = remember(all, chip, q, sort, f) {
        val words = fold(q).split(Regex("\\s+")).filter { it.isNotEmpty() }
        all.filter { v ->
            (chip.isEmpty() || (v.optJSONArray("watch")?.strs() ?: v.strs("people").map { "p:$it" }).contains(chip)) &&
                (words.isEmpty() || fold(listOf(v.str("title"), v.str("uploader"), v.str("description")).plus(v.strs("tags")).plus(v.strs("stars")).plus(v.strs("music")).joinToString(" ")).let { hay -> words.all { hay.contains(it) } }) &&
                (f.uploaders.isEmpty() || v.str("uploader") in f.uploaders) &&
                (f.tags.isEmpty() || f.tags.any { it in v.strs("tags") }) &&
                (f.minMin.isEmpty() || v.dbl("seconds") >= (f.minMin.toIntOrNull() ?: 0) * 60) &&
                (f.maxMin.isEmpty() || v.dbl("seconds") <= (f.maxMin.toIntOrNull() ?: 0) * 60) &&
                (f.quality == 0 || minOf(v.int("width"), v.int("height")) >= f.quality * 0.95) &&
                (f.within == 0 || (v.dbl("uploaded_ts") > 0 && System.currentTimeMillis() / 1000.0 - v.dbl("uploaded_ts") <= f.within * 86400)) &&
                (f.state != "new" || (fresh(v) && !v.bool("in_library"))) && (f.state != "out" || !v.bool("in_library")) && (f.state != "in" || v.bool("in_library")) &&
                (!f.named || v.strs("named").isNotEmpty()) && (f.minRating == 0 || (v.num("rating") ?: -1.0) >= f.minRating)
        }.sortedWith(when (sort) {
            "oldest" -> compareBy { it.dbl("uploaded_ts") }
            "found" -> compareByDescending { it.dbl("found_at") }
            "views" -> compareByDescending { it.dbl("views") }
            "likes" -> compareByDescending { it.dbl("likes") }
            "rating" -> compareByDescending { it.dbl("rating") }
            "longest" -> compareByDescending { it.dbl("seconds") }
            "shortest" -> compareBy { it.num("seconds") ?: 1e9 }
            "title" -> compareBy(String.CASE_INSENSITIVE_ORDER) { it.str("title") }
            "uploader" -> compareBy<JSONObject, String>(String.CASE_INSENSITIVE_ORDER) { it.str("uploader") }.thenByDescending { it.dbl("uploaded_ts") }
            else -> compareByDescending { it.dbl("uploaded_ts") }
        })
    }
    val chips = d.objs("watched").ifEmpty { d.objs("people").map { jo("key" to "p:" + it.str("name"), "label" to it.str("name"), "performer" to it.str("name"), "count" to it.int("count")) } }
    val chipPerformer = chips.firstOrNull { it.str("key") == chip }?.str("performer").orEmpty()
    val tv = remember { isTv(context) }
    LazyVerticalGrid(videoColumns(app.ui, tv), Modifier.fillMaxSize(), contentPadding = ListPadding,
        horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item(span = { GridItemSpan(maxLineSpan) }) {
            Column {
                d.obj("last")?.let { last ->
                    Hint("Read ${Fmt.number(last.dbl("read"))} uploads back to ${Fmt.dateTime(last.num("back_to"))} · ${last.int("found")} found" +
                        (if (last.bool("limited")) " · stopped at the page limit" else "") + (if (last.int("errors") > 0) " · PMVHaven didn't answer every request" else ""))
                }
                OutlinedTextField(q, setQ, singleLine = true, placeholder = { Text("Search the Radar…") }, modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp),
                    leadingIcon = { Icon(Ic.Search, null) })
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Chip("Everything ${all.size}", color = accent, selected = chip.isEmpty()) { setChip("") }
                    chips.forEach { c ->
                        val isRule = c.str("rule").isNotEmpty()
                        val color = if (isRule) ruleColor(c.str("color")) else accent
                        val label = (if (isRule) "◆ " else if (app.session.isFavorite(c.str("label"))) "♥ " else "◎ ") + c.str("label") + " " + c.int("count")
                        Chip(label, color = color, selected = chip == c.str("key"), dashed = c.int("count") == 0) { setChip(if (chip == c.str("key")) "" else c.str("key")) }
                    }
                }
                if (chipPerformer.isNotEmpty()) TextButton(onClick = {
                    entry.task(context) {
                        val r = app.api.post("/api/radar/performer", jo("name" to chipPerformer))
                        context.toast(if (r.int("new") > 0) "Found ${r.int("new")} new videos of $chipPerformer" else "Nothing new of $chipPerformer", long = true)
                    }
                }) { Icon(Ic.Radar, null, Modifier.size(16.dp)); Text("  Look for $chipPerformer now") }
                if (videos.isEmpty()) Empty(if (all.isEmpty()) "The Radar hasn't found anything yet. It looks once a day (Management → Scheduler)." else "Nothing matches.", Ic.Radar)
            }
        }
        items(videos, key = { it.str("id") }) { v -> RadarCard(v, accent, onOpen = {
            if (v.bool("in_library") && v.str("library_state") == "done") nav.go(Route.Video(v.str("library_id").ifEmpty { v.str("id") })) else onOpen(v)
        }, onAdd = { onAdd(v) }, onHide = { onHide(v) }) }
        item(span = { GridItemSpan(maxLineSpan) }) { MiniPlayerGap() }
    }
}

/** A Radar video's card: favourites ♥, performers watched by a rule ◎, the rules it matched in their colours. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun RadarCard(v: JSONObject, accent: Color, onOpen: () -> Unit, onAdd: () -> Unit, onHide: () -> Unit) {
    val app = LocalApp.current
    val owned = v.bool("in_library") && v.str("library_state") == "done"
    Surface(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).combinedClickable(onClick = onOpen, onLongClick = onHide),
        shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.surface, border = BorderStroke(1.dp, accent.copy(alpha = 0.35f))) {
        Column(Modifier.background(if (owned) Color.Black.copy(alpha = 0.25f) else Color.Transparent)) {
            Box(Modifier.fillMaxWidth().aspectRatio(16f / 9f)) {
                Thumb(app.api.abs(v.str("thumbnail")), Modifier.fillMaxSize())
                if (fresh(v) && !v.bool("in_library")) Badge("NEW", Modifier.align(Alignment.TopStart).padding(5.dp), color = accent, textColor = Color.Black)
                v.num("seconds")?.let { Badge(Fmt.duration(it), Modifier.align(Alignment.BottomEnd).padding(5.dp)) }
                if (v.bool("hidden")) Badge("Hidden · " + (REASONS.firstOrNull { it.first == v.str("hidden_reason") }?.second ?: v.str("hidden_reason").ifEmpty { "no reason" }),
                    Modifier.align(Alignment.Center))
                if (v.bool("in_library")) Badge(if (v.str("library_state") == "adding") "Adding to your library…" else "In your library", Modifier.align(Alignment.BottomStart).padding(5.dp), color = accent, textColor = Color.Black)
                else if (app.session.can("videos.add")) IconButton(onClick = onAdd, modifier = Modifier.align(Alignment.TopEnd).padding(2.dp).clip(CircleShape).background(Color(0xAA000000))) {
                    Icon(Ic.Download, "Add to library", tint = accent)
                }
            }
            Column(Modifier.padding(10.dp)) {
                Text(v.str("title"), style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Chips(Modifier.padding(top = 4.dp)) {
                    val favs = v.strs("favs")
                    v.strs("people").forEach { p ->
                        val named = p in v.strs("named")
                        Chip((if (favs.any { it.equals(p, true) }) "♥ " else "◎ ") + p + if (named) " · in the title" else "", color = accent, dashed = named)
                    }
                    val rules = v.objs("rules").ifEmpty { v.strs("why").map { jo("id" to it, "label" to it, "color" to "") } }
                    rules.forEach { r -> Chip("◆ " + r.str("label"), color = ruleColor(r.str("color"))) }
                }
                Text(listOfNotNull(v.str("uploader").takeIf { it.isNotEmpty() }, Fmt.ago(v.num("uploaded_ts")).takeIf { it.isNotEmpty() },
                    v.num("views")?.let { Fmt.compact(it) + " views" }).joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 4.dp))
            }
        }
    }
}

/** A Radar video's details: plays straight from PMVHaven (its HLS streams; no browser rules on the phone), add / hide / open. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RadarSheet(v: JSONObject, accent: Color, onDismiss: () -> Unit, onAdd: () -> Unit, onHide: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    val sheet = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var playing by remember { mutableStateOf(false) }
    var original by remember { mutableStateOf(false) }
    val id = "radar:" + v.str("id")
    DisposableEffect(Unit) {
        onDispose { if (app.playback.current?.id == id) app.playback.stop() }
    }
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = sheet) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom = 32.dp)) {
            if (playing && app.playback.current?.id == id) {
                DisposableEffect(id) { app.playback.onPage = id; onDispose { if (app.playback.onPage == id) app.playback.onPage = "" } }
                PlayerSurface(Modifier.fillMaxWidth().aspectRatio(16f / 9f))
            } else Box(Modifier.fillMaxWidth().aspectRatio(16f / 9f).clickable {
                val hls = v.str("hls")
                val uri = if (hls.isNotEmpty() && !original) hls else v.str("original").ifEmpty { app.api.url("/api/radar/${Api.enc(v.str("id"))}/via/file") }
                app.playback.play(context, PlayItem(id, v.str("title"), uri, online = true, startMs = 0, track = false, hls = hls.isNotEmpty() && !original),
                    autoStart = true)
                playing = true
            }) {
                Thumb(app.api.abs(v.str("thumbnail")), Modifier.fillMaxSize())
                Icon(Ic.Play, "Play", Modifier.align(Alignment.Center).size(56.dp).clip(CircleShape).background(Color(0xAA000000)).padding(12.dp), tint = accent)
            }
            Column(Modifier.padding(horizontal = 16.dp, vertical = 10.dp)) {
                Text(v.str("title"), style = MaterialTheme.typography.titleLarge)
                Text(listOfNotNull(v.num("seconds")?.let { Fmt.duration(it) }, if (v.int("height") > 0) "${minOf(v.int("width"), v.int("height"))}p" else null,
                    v.num("views")?.let { Fmt.compact(it) + " views" }, v.num("likes")?.let { Fmt.compact(it) + " likes" }, v.num("rating")?.let { "${it.toInt()} %" },
                    v.str("uploader").takeIf { it.isNotEmpty() }, Fmt.ago(v.num("uploaded_ts")).takeIf { it.isNotEmpty() }).joinToString(" · "),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(vertical = 8.dp)) {
                    if (!v.bool("in_library") && app.session.can("videos.add")) PrimaryButton("Add to library", icon = Ic.Download, onClick = onAdd)
                    GhostButton(if (v.bool("hidden")) "Show again" else "Hide", onClick = { onHide(); onDismiss() })
                    GhostButton("PMVHaven", icon = Ic.External) { runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(v.str("page")))) } }
                }
                if (v.str("hls").isNotEmpty() && v.str("original").isNotEmpty()) SwitchRow("Play the original file", original, hint = "Off: PMVHaven's streams (they adjust to your connection).") { original = it; playing = false }
                val rules = v.objs("rules").ifEmpty { v.strs("why").map { jo("label" to it, "color" to "") } }
                if (rules.isNotEmpty()) { SectionTitle("Matched your rules"); Chips { rules.forEach { r -> Chip("◆ " + r.str("label"), color = ruleColor(r.str("color"))) } } }
                if (v.strs("stars").isNotEmpty()) { SectionTitle("Performers"); Chips { v.strs("stars").forEach { s -> Chip(s, color = if (v.strs("people").any { it.equals(s, true) }) accent else null) } } }
                if (v.strs("tags").isNotEmpty()) { SectionTitle("Tags"); Chips { v.strs("tags").forEach { Chip(it) } } }
                if (v.strs("music").isNotEmpty()) { SectionTitle("Music"); Chips { v.strs("music").forEach { Chip("♪ $it") } } }
                if (v.str("description").isNotEmpty()) { SectionTitle("Description"); Text(v.str("description"), style = MaterialTheme.typography.bodyMedium) }
            }
        }
    }
}

@Composable
private fun RadarFilterDialog(f: RadarFilters, videos: List<JSONObject>, onDismiss: () -> Unit, onApply: (RadarFilters) -> Unit) {
    var x by remember { mutableStateOf(f) }
    var pick by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = { onApply(x); onDismiss() }, title = { Text("Radar filters") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                ChoiceLikeRow("Uploader", x.uploaders.joinToString(", ").ifEmpty { "Any" }) { pick = "uploaders" }
                ChoiceLikeRow("Tag", x.tags.joinToString(", ").ifEmpty { "Any" }) { pick = "tags" }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Field(x.minMin, { x = x.copy(minMin = it.filter { c -> c.isDigit() }) }, "From (min)", modifier = Modifier.weight(1f), keyboard = androidx.compose.ui.text.input.KeyboardType.Number)
                    Field(x.maxMin, { x = x.copy(maxMin = it.filter { c -> c.isDigit() }) }, "To (min)", modifier = Modifier.weight(1f), keyboard = androidx.compose.ui.text.input.KeyboardType.Number)
                }
                ChoiceRow("Quality", x.quality.toString(), listOf("0" to "Any", "720" to "720p+", "1080" to "1080p+", "1440" to "1440p+", "2160" to "2160p (4K)")) { x = x.copy(quality = it.toInt()) }
                ChoiceRow("Uploaded", x.within.toString(), listOf("0" to "Any day", "1" to "Last 24 hours", "3" to "Last 3 days", "7" to "Last week")) { x = x.copy(within = it.toInt()) }
                ChoiceRow("Show", x.state, listOf("" to "Any", "new" to "New (last 24 hours)", "out" to "Not in your library", "in" to "In your library")) { x = x.copy(state = it) }
                SwitchRow("A performer named in the title", x.named) { x = x.copy(named = it) }
                SliderRow("Rating at least", x.minRating.toFloat(), 0f..100f, format = { if (it <= 0f) "Any" else "${it.toInt()} %" }) { x = x.copy(minRating = it.toInt()) }
            }
        },
        confirmButton = { TextButton(onClick = { onApply(x); onDismiss() }) { Text("Show") } },
        dismissButton = { TextButton(onClick = { x = RadarFilters() }) { Text("Clear") } })
    if (pick.isNotEmpty()) {
        val opts = if (pick == "uploaders") videos.map { it.str("uploader") }.filter { it.isNotEmpty() }.distinct().sortedWith(String.CASE_INSENSITIVE_ORDER)
        else videos.flatMap { it.strs("tags") }.distinct().sortedWith(String.CASE_INSENSITIVE_ORDER)
        val k = pick
        MultiPickDialog(if (k == "uploaders") "Uploader" else "Tag", opts, if (k == "uploaders") x.uploaders else x.tags, onDismiss = { pick = "" }) {
            x = if (k == "uploaders") x.copy(uploaders = it) else x.copy(tags = it)
        }
    }
}

// ------------------------------------------------------------------ What I watch (4.4.0: named, coloured rules)
private val FIELDS = listOf("performer" to "Performer", "tag" to "Tag", "uploader" to "Uploader", "creator" to "Creator")
private fun partText(p: JSONObject) = if (p.str("field") == "performer") p.str("value") else (FIELDS.firstOrNull { it.first == p.str("field") }?.second ?: p.str("field")) + ": " + p.str("value")
private fun autoName(r: JSONObject) = r.objs("all").joinToString(" + ") { partText(it) }.ifEmpty { "New rule" }
private fun ruleName(r: JSONObject) = r.str("name").trim().ifEmpty { autoName(r) }

/**
 * What you watch on the Radar: your favourite performers (can be switched off), rules -- each its
 * own section with a name, a colour, on / off and its parts (every part must match) -- and what
 * never shows. Saved for you only.
 */
@Composable
fun RadarWatchScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val load = rememberLoad("watch") { app.api.get("/api/radar/watch") }
    var w by keepState("w") { JSONObject() }
    var saved by keepState("saved") { "" }
    var sel by keepState("sel") { "fav" }     // "fav" | "ex" | rule index
    var tick by remember { mutableIntStateOf(0) }
    LaunchedEffect(load.data) {
        val d = load.data ?: return@LaunchedEffect
        if (saved.isEmpty()) { w = d.obj("watch")?.copy() ?: JSONObject(); saved = w.toString() }
    }
    fun change(block: (JSONObject) -> Unit) { val n = w.copy(); block(n); w = n; tick++ }
    val dirty = saved.isNotEmpty() && w.toString() != saved
    val d = load.data
    val limits = d?.obj("limits")
    val colors = d?.strs("colors")?.ifEmpty { null } ?: RULE_COLORS.keys.toList()
    fun options(field: String): List<String> {
        val list = d?.obj("suggest")?.strs(field).orEmpty()
        return if (field == "performer") (d?.strs("favourites").orEmpty() + list).distinct() else list
    }
    fun save(lookNow: Boolean) {
        val rules = w.objs("rules")
        val empty = rules.indexOfFirst { it.objs("all").isEmpty() }
        if (empty >= 0) { sel = empty.toString(); context.toast("Give the rule at least one part, or delete it"); return }
        entry.task(context, if (lookNow) "Saved — looking for new videos now (see Tasks)" else "Saved — the next look finds what you added") {
            val r = app.api.put("/api/radar/watch", w)
            w = r.obj("watch")?.copy() ?: w
            saved = w.toString()
            if (lookNow) app.api.post("/api/radar/run")
        }
    }
    Screen(
        title = "What I watch",
        subtitle = if (dirty) "Not saved yet" else "",
        actions = {
            if (app.session.can("settings.manage")) TextButton(enabled = dirty, onClick = { save(true) }) { Text("Save + look") }
            TextButton(enabled = dirty, onClick = { save(false) }) { Text("Save") }
        },
    ) { pad ->
        if (d == null || saved.isEmpty()) { if (load.error.isNotEmpty()) ErrorBox(load.error, { load.reload() }, Modifier.padding(pad)) else Loading(Modifier.padding(pad)); return@Screen }
        val rules = w.objs("rules")
        LazyColumn(Modifier.padding(pad).fillMaxSize(), contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            // the list on top: favourites, each rule, never show
            item {
                Panel {
                    SectionRow("♥", "My favourite performers", if (w.bool("favourites", true)) "${d.strs("favourites").size}" else "off", null, sel == "fav") { sel = "fav" }
                    Text("RULES ${rules.size}", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 8.dp, bottom = 2.dp))
                    rules.forEachIndexed { i, r ->
                        SectionRow("", ruleName(r), if (!r.bool("on", true)) "off" else if (r.objs("all").isEmpty()) "empty" else "", ruleColor(r.str("color")), sel == i.toString(),
                            off = !r.bool("on", true)) { sel = i.toString() }
                    }
                    TextButton(onClick = {
                        if (rules.size >= (limits?.int("rules") ?: 100)) { context.toast("At most ${limits?.int("rules") ?: 100} rules"); return@TextButton }
                        val used = rules.map { it.str("color").ifEmpty { "amber" } }.toSet()
                        val color = colors.firstOrNull { it !in used } ?: "amber"
                        change { it.put("rules", (it.optJSONArray("rules") ?: JSONArray()).put(jo("id" to "", "name" to "", "color" to if (color == "amber") "" else color, "on" to true, "all" to JSONArray()))) }
                        sel = rules.size.toString()
                    }) { Icon(Ic.Plus, null, Modifier.size(16.dp)); Text("  New rule") }
                    SectionRow("⊘", "Never show", "${w.objs("exclude").size}", null, sel == "ex") { sel = "ex" }
                }
            }
            item {
                Panel {
                    when {
                        sel == "fav" -> {
                            Text("My favourite performers", style = MaterialTheme.typography.titleMedium)
                            SwitchRow("Look for my favourite performers' new videos", w.bool("favourites", true), hint = "Switch this off to see only what your rules find.") { v -> change { it.put("favourites", v) } }
                            Hint("You have ${d.strs("favourites").size} favourite performers.")
                            TextButton(onClick = { nav.go(Route.Performers) }) { Text("Pick favourites") }
                        }
                        sel == "ex" -> {
                            Text("Never show", style = MaterialTheme.typography.titleMedium)
                            Hint("Videos with any of these never show for you, even with a favourite in them.")
                            PartsEditor(w.objs("exclude"), ::options, limit = limits?.int("exclude") ?: 200) { parts -> change { it.put("exclude", ja(parts)) } }
                        }
                        else -> {
                            val i = sel.toIntOrNull() ?: -1
                            val r = rules.getOrNull(i)
                            if (r == null) Hint("Pick a rule above.") else RuleEditor(r, i, rules, colors, limits, ::options,
                                onChange = { nr -> change { o -> val arr = o.optJSONArray("rules") ?: JSONArray(); arr.put(i, nr) } },
                                onMove = { step -> val j = i + step; if (j in rules.indices) change { o -> val list = rules.toMutableList(); list.add(j, list.removeAt(i)); o.put("rules", ja(list)) }; sel = j.toString() },
                                onDuplicate = {
                                    change { o -> val list = rules.toMutableList(); list.add(i + 1, r.copy().put("id", "").put("name", if (r.str("name").isNotEmpty()) (r.str("name") + " (copy)").take(limits?.int("name") ?: 60) else "")); o.put("rules", ja(list)) }
                                    sel = (i + 1).toString()
                                },
                                onDelete = { change { o -> o.put("rules", ja(rules.filterIndexed { j, _ -> j != i })) }; sel = if (rules.size > 1) (i.coerceAtMost(rules.size - 2)).toString() else "fav" })
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SectionRow(mark: String, name: String, end: String, color: Color?, on: Boolean, off: Boolean = false, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small)
        .background(if (on) MaterialTheme.colorScheme.primary.copy(alpha = 0.14f) else Color.Transparent)
        .border(1.dp, if (on) MaterialTheme.colorScheme.primary else Color.Transparent, MaterialTheme.shapes.small)
        .clickable(onClick = onClick).padding(horizontal = 10.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        if (color != null) Dot(color, 12.dp) else Text(mark, color = MaterialTheme.colorScheme.primary)
        Text(name, modifier = Modifier.weight(1f).padding(start = 10.dp), maxLines = 1, overflow = TextOverflow.Ellipsis,
            textDecoration = if (off) TextDecoration.LineThrough else null, color = if (off) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface)
        if (end.isNotEmpty()) Text(end, style = MaterialTheme.typography.labelSmall, color = if (end == "empty") Color(0xFFFBBF24) else MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun RuleEditor(r: JSONObject, index: Int, rules: List<JSONObject>, colors: List<String>, limits: JSONObject?, options: (String) -> List<String>,
                       onChange: (JSONObject) -> Unit, onMove: (Int) -> Unit, onDuplicate: () -> Unit, onDelete: () -> Unit) {
    val maxName = limits?.int("name") ?: 60
    Row(verticalAlignment = Alignment.CenterVertically) {
        Dot(ruleColor(r.str("color")), 18.dp)
        Field(r.str("name"), { onChange(r.copy().put("name", it.take(maxName))) }, "Rule name", placeholder = autoName(r), modifier = Modifier.weight(1f).padding(start = 10.dp))
    }
    Hint("The name shows on its chip on the Radar and in notifications. Empty: its parts are shown.")
    Row(Modifier.horizontalScroll(rememberScrollState()).padding(vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        colors.forEach { c ->
            val selected = r.str("color").ifEmpty { "amber" } == c
            Box(Modifier.size(32.dp).clip(CircleShape).background(ruleColor(c))
                .border(if (selected) 3.dp else 0.dp, MaterialTheme.colorScheme.onSurface, CircleShape)
                .clickable { onChange(r.copy().put("color", if (c == "amber") "" else c)) })
        }
    }
    SwitchRow("On — this rule looks for videos", r.bool("on", true)) { onChange(r.copy().put("on", it)) }
    SectionTitle("Parts")
    Hint("A video shows up when it matches every part of the rule. Rules that share some parts are separate rules.")
    PartsEditor(r.objs("all"), options, limit = limits?.int("parts") ?: 6, joiner = "+") { parts -> onChange(r.copy().put("all", ja(parts))) }
    val key = { x: JSONObject -> x.objs("all").map { it.str("field") + ":" + fold(it.str("value")) }.sorted().joinToString("|") }
    rules.firstOrNull { it !== r && it.objs("all").isNotEmpty() && key(it) == key(r) }?.let { other ->
        Text("“${ruleName(other)}” has exactly these parts already; only one of them is kept.", color = Color(0xFFFBBF24), style = MaterialTheme.typography.bodySmall)
    }
    Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        IconButton(enabled = index > 0, onClick = { onMove(-1) }) { Icon(Ic.ArrowUp, "Move up") }
        IconButton(enabled = index < rules.lastIndex, onClick = { onMove(1) }) { Icon(Ic.ArrowDown, "Move down") }
        GhostButton("Duplicate", icon = Ic.Copy, onClick = onDuplicate)
        GhostButton("Delete", icon = Ic.Trash, danger = true, onClick = onDelete)
    }
}

/** Parts (performer / tag / uploader / creator: a value), with suggestions while typing. */
@Composable
private fun PartsEditor(parts: List<JSONObject>, options: (String) -> List<String>, limit: Int, joiner: String = "", onChange: (List<JSONObject>) -> Unit) {
    val context = LocalContext.current
    var field by remember { mutableStateOf(FIELDS[0].first) }
    var value by remember { mutableStateOf("") }
    Chips(Modifier.padding(vertical = 6.dp)) {
        parts.forEachIndexed { i, p ->
            if (i > 0 && joiner.isNotEmpty()) Text(joiner, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Chip(partText(p) + "  ×", color = if (p.str("field") == "performer") MaterialTheme.colorScheme.primary else null) { onChange(parts.filterIndexed { j, _ -> j != i }) }
        }
    }
    if (parts.isEmpty()) Hint("Nothing yet.")
    fun add(v: String) {
        val t = v.trim()
        if (t.isEmpty()) return
        if (parts.any { it.str("field") == field && fold(it.str("value")) == fold(t) }) { value = ""; return }
        if (parts.size >= limit) { context.toast("At most $limit"); return }
        onChange(parts + jo("field" to field, "value" to t))
        value = ""
    }
    Segments(FIELDS, field) { field = it }
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 6.dp)) {
        Field(value, { value = it.take(100) }, "Name…", modifier = Modifier.weight(1f), onDone = { add(value) })
        TextButton(enabled = value.isNotBlank(), onClick = { add(value) }) { Text(if (parts.isEmpty() || joiner.isEmpty()) "Add" else "And…") }
    }
    val sugg = remember(value, field) {
        val q = fold(value)
        if (q.length < 1) emptyList() else options(field).filter { fold(it).contains(q) }.take(8)
    }
    if (sugg.isNotEmpty()) Chips(Modifier.padding(top = 4.dp)) { sugg.forEach { s -> Chip(s, icon = Ic.Plus) { add(s) } } }
}
