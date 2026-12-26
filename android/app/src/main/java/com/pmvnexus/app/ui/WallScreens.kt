package com.pmvnexus.app.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.exponentialDecay
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.core.graphics.drawable.toBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pmvnexus.app.int
import com.pmvnexus.app.objs
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt
import kotlin.random.Random

/** A dot of the connections graph. */
private class GNode(val id: String, val name: String, val gender: String, val videos: Int,
                    val kind: String = "dot", val img: String = "", val vid: String = "", val pinned: Boolean = false) { var x = 0f; var y = 0f; var vx = 0f; var vy = 0f }
private class GEdge(val a: Int, val b: Int, val shared: Int)
private class Graph(val nodes: List<GNode>, val edges: List<GEdge>, val videos: List<JSONObject>)

/** Who appears with whom (or which tags go together): a 2D graph; drag to move, pinch to zoom, tap a dot. */
@Composable
fun ConnectionsScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    var mode by keepState("mode") { "performers" }
    var minShared by keepState("min") { 1 }
    var maxNodes by keepState("max") { 120 }
    val load = rememberLoad("wall", mode) { if (mode == "tags") app.api.get("/api/tags/wall") else app.api.get("/api/performers/wall") }
    var graph by remember { mutableStateOf<Graph?>(null) }
    var selected by remember { mutableIntStateOf(-1) }
    // 4.5.0: a performer (or tag) in the middle with their videos, as on the web (tap a dot); null = everyone
    var focus by keepState("focus") { "" }
    var withCo by keepState("withCo") { false }
    if (focus.isNotEmpty() && load.data != null) {
        FocusScreen(load.data!!, mode, focus, withCo, minShared, onWithCo = { withCo = it }, onFocus = { focus = it })
        return
    }
    var scale by remember { mutableFloatStateOf(1f) }
    var pan by remember { mutableStateOf(Offset.Zero) }
    var frame by remember { mutableIntStateOf(0) }
    LaunchedEffect(load.data, minShared, maxNodes) {
        val d = load.data ?: return@LaunchedEffect
        graph = withContext(Dispatchers.Default) { buildGraph(d, mode, minShared, maxNodes) }
        selected = -1
        // settle the layout: a few hundred steps of a simple force simulation, drawn as it goes
        val g = graph ?: return@LaunchedEffect
        for (step in 0 until 300) {
            withContext(Dispatchers.Default) { repeat(2) { layoutStep(g, 1f - step / 320f) } }
            frame++
        }
    }
    val text = rememberTextMeasurer()
    val labelColor = MaterialTheme.colorScheme.onSurface
    val lineColor = MaterialTheme.colorScheme.onSurfaceVariant
    val accent = MaterialTheme.colorScheme.primary
    Screen(
        title = "Connections",
        subtitle = graph?.let { "${it.nodes.size} ${if (mode == "tags") "tags" else "performers"} · ${it.edges.size} links" } ?: "",
        actions = {
            IconButton(onClick = { graph?.let { g -> if (g.nodes.isNotEmpty()) { selected = Random.nextInt(g.nodes.size); val n = g.nodes[selected]; pan = Offset(-n.x * scale, -n.y * scale) } } }) { Icon(Ic.Dice, "Random") }
            OverflowMenu(listOf(
                MenuItem(if (mode == "tags") "Show performers" else "Show tags", Ic.Tag) { mode = if (mode == "tags") "performers" else "tags" },
                MenuItem("At least 1 shared video") { minShared = 1 },
                MenuItem("At least 2 shared videos") { minShared = 2 },
                MenuItem("At least 3 shared videos") { minShared = 3 },
                MenuItem("Up to 60 dots") { maxNodes = 60 },
                MenuItem("Up to 120 dots") { maxNodes = 120 },
                MenuItem("Up to 250 dots") { maxNodes = 250 },
                MenuItem("Back to the middle", Ic.Home) { pan = Offset.Zero; scale = 1f },
            ))
        },
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            val g = graph
            if (g == null) { if (load.error.isNotEmpty()) ErrorBox(load.error, { load.reload() }) else Loading(); return@Box }
            if (g.nodes.isEmpty()) { Empty("Nothing to connect yet.", Ic.Graph); return@Box }
            BoxWithConstraints(Modifier.fillMaxSize()) {
                val w = constraints.maxWidth.toFloat()
                val h = constraints.maxHeight.toFloat()
                Canvas(Modifier.fillMaxSize()
                    .pointerInput(g) { detectTransformGestures { _, p, zoom, _ -> scale = (scale * zoom).coerceIn(0.2f, 6f); pan += p } }
                    .pointerInput(g, scale, pan) {
                        detectTapGestures { tap ->
                            val wx = (tap.x - w / 2 - pan.x) / scale
                            val wy = (tap.y - h / 2 - pan.y) / scale
                            var best = -1
                            var bestD = Float.MAX_VALUE
                            g.nodes.forEachIndexed { i, n -> val dx = n.x - wx; val dy = n.y - wy; val dd = dx * dx + dy * dy; if (dd < bestD) { bestD = dd; best = i } }
                            selected = -1
                            if (best >= 0 && sqrt(bestD) * scale < 40f) focus = g.nodes[best].id
                        }
                    }) {
                    frame.let { }
                    val cx = w / 2 + pan.x
                    val cy = h / 2 + pan.y
                    fun sx(x: Float) = cx + x * scale
                    fun sy(y: Float) = cy + y * scale
                    val maxShared = g.edges.maxOfOrNull { it.shared }?.coerceAtLeast(1) ?: 1
                    for (e in g.edges) {
                        val a = g.nodes[e.a]; val b = g.nodes[e.b]
                        val hot = selected == e.a || selected == e.b
                        drawLine(if (hot) accent else lineColor, Offset(sx(a.x), sy(a.y)), Offset(sx(b.x), sy(b.y)),
                            strokeWidth = if (hot) 2.5f else 1f, alpha = if (hot) 0.9f else (0.15f + 0.5f * e.shared / maxShared).coerceAtMost(0.6f))
                    }
                    val maxVideos = g.nodes.maxOf { it.videos }.coerceAtLeast(1)
                    g.nodes.forEachIndexed { i, n ->
                        val r = (5f + 14f * sqrt(n.videos.toFloat() / maxVideos)) * scale.coerceIn(0.6f, 2f)
                        val color = if (mode == "tags") parseColor(app.shared.chipColor("tag")) else parseColor(app.shared.chipColor(n.gender))
                        drawCircle(color, r, Offset(sx(n.x), sy(n.y)))
                        if (i == selected) drawCircle(accent, r + 5f, Offset(sx(n.x), sy(n.y)), style = Stroke(3f))
                        if (scale > 1.3f || i == selected || n.videos >= maxVideos * 0.5f) {
                            val layout = text.measure(n.name, TextStyle(fontSize = 11.sp, color = labelColor))
                            drawText(layout, topLeft = Offset(sx(n.x) - layout.size.width / 2f, sy(n.y) + r + 2f))
                        }
                    }
                }
            }
            if (selected >= 0 && selected < g.nodes.size) {
                val n = g.nodes[selected]
                val linked = g.edges.filter { it.a == selected || it.b == selected }.sortedByDescending { it.shared }
                Surface(Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(8.dp), shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.surfaceContainerHigh, shadowElevation = 6.dp) {
                    Column(Modifier.padding(14.dp)) {
                        Text(n.name, style = MaterialTheme.typography.titleMedium)
                        Hint("${n.videos} videos · with ${linked.size} " + if (mode == "tags") "tags" else "performers")
                        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            linked.take(20).forEach { e -> val o = g.nodes[if (e.a == selected) e.b else e.a]; Chip("${o.name} ${e.shared}") { selected = if (e.a == selected) e.b else e.a } }
                        }
                        Row {
                            if (mode == "performers") TextButton(onClick = { nav.go(Route.Performer(n.name)) }) { Text("Open") }
                            TextButton(onClick = { nav.go(Route.Library(mapOf((if (mode == "tags") "tags" else "performers") to listOf(n.name)), n.name)) }) { Text("Their videos") }
                            TextButton(onClick = { selected = -1 }) { Text("Close") }
                        }
                    }
                }
            }
        }
    }
}

private fun buildGraph(d: JSONObject, mode: String, minShared: Int, maxNodes: Int): Graph {
    val people = if (mode == "tags") d.objs("tags") else d.objs("performers")
    val videos = d.objs("videos")
    val top = people.sortedByDescending { it.int("videos") }.take(maxNodes)
    val index = HashMap<String, Int>()
    val nodes = top.mapIndexed { i, p -> index[p.str("id")] = i; GNode(p.str("id"), p.str("name"), p.str("gender", "unknown"), p.int("videos")) }
    val pairs = HashMap<Long, Int>()
    for (v in videos) {
        val cast = v.strs("cast").mapNotNull { index[it] }.distinct().sorted()
        for (i in cast.indices) for (j in i + 1 until cast.size) {
            val key = cast[i].toLong() * 100000 + cast[j]
            pairs[key] = (pairs[key] ?: 0) + 1
        }
    }
    val edges = pairs.filter { it.value >= minShared }.map { (k, n) -> GEdge((k / 100000).toInt(), (k % 100000).toInt(), n) }
    val rnd = Random(7)
    nodes.forEach { it.x = rnd.nextFloat() * 600 - 300; it.y = rnd.nextFloat() * 600 - 300 }
    return Graph(nodes, edges, videos)
}

/** One step of a force layout: everything pushes apart, links pull together, all drift to the middle. */
private fun layoutStep(g: Graph, heat: Float) {
    val n = g.nodes
    val k = 60f
    for (a in n) { a.vx = 0f; a.vy = 0f }
    for (i in n.indices) {
        val a = n[i]
        for (j in i + 1 until n.size) {
            val b = n[j]
            var dx = a.x - b.x; var dy = a.y - b.y
            var d2 = dx * dx + dy * dy
            if (d2 < 0.01f) { dx = 0.1f; dy = 0.1f; d2 = 0.02f }
            if (d2 > 250000f) continue
            val f = k * k / d2
            a.vx += dx * f; a.vy += dy * f; b.vx -= dx * f; b.vy -= dy * f
        }
    }
    for (e in g.edges) {
        val a = n[e.a]; val b = n[e.b]
        val dx = a.x - b.x; val dy = a.y - b.y
        val d = sqrt(dx * dx + dy * dy).coerceAtLeast(0.1f)
        val f = (d - k) / d * 0.06f * min(e.shared, 5)
        a.vx -= dx * f; a.vy -= dy * f; b.vx += dx * f; b.vy += dy * f
    }
    val limit = 12f * max(heat, 0.05f)
    for (a in n) {
        if (a.pinned) continue
        a.vx -= a.x * 0.01f; a.vy -= a.y * 0.01f
        val v = sqrt(a.vx * a.vx + a.vy * a.vy)
        val s = if (v > limit) limit / v else 1f
        a.x += a.vx * s; a.y += a.vy * s
    }
}

/** 4.5.0: someone in the middle (the web's Connections click): their videos around them as thumbnails and, with
 * "Also who they're with", the others in those videos. Tap a video for it, another performer to put them in the middle. */
private fun buildFocus(d: JSONObject, mode: String, focus: String, withCo: Boolean, minShared: Int): Graph? {
    val dots = (if (mode == "tags") d.objs("tags") else d.objs("performers")).associateBy { it.str("id") }
    val me = dots[focus] ?: return null
    val videos = d.objs("videos")
    val mine = videos.filter { focus in it.strs("cast") }.take(150)
    val pairs = HashMap<String, Int>()
    for (v in mine) for (c in v.strs("cast")) if (c != focus) pairs[c] = (pairs[c] ?: 0) + 1
    val nodes = ArrayList<GNode>()
    val index = HashMap<String, Int>()
    fun add(n: GNode): Int = index.getOrPut(n.id) { nodes.add(n); nodes.size - 1 }
    val center = add(GNode(focus, me.str("name"), me.str("gender", "unknown"), me.int("videos"), "center", me.str("photo"), pinned = true))
    val edges = ArrayList<GEdge>()
    for (v in mine) {
        val vi = add(GNode("v:" + v.str("id"), v.str("title"), "", 0, "video", v.str("thumb"), v.str("id")))
        edges += GEdge(center, vi, 1)
        if (!withCo) continue
        for (c in v.strs("cast")) {
            if (c == focus || (pairs[c] ?: 0) < minShared) continue
            val o = dots[c] ?: continue
            edges += GEdge(vi, add(GNode(c, o.str("name"), o.str("gender", "unknown"), o.int("videos"), "dot", o.str("photo"))), 1)
        }
    }
    val rnd = Random(11)
    nodes.forEach { if (!it.pinned) { val a = rnd.nextFloat() * 6.283f; val r = 120f + rnd.nextFloat() * 160f; it.x = kotlin.math.cos(a) * r; it.y = kotlin.math.sin(a) * r } }
    return Graph(nodes, edges, mine)
}

@Composable
private fun FocusScreen(d: JSONObject, mode: String, focus: String, withCo: Boolean, minShared: Int, onWithCo: (Boolean) -> Unit, onFocus: (String) -> Unit) {
    val app = LocalApp.current
    val nav = LocalNav.current
    val context = androidx.compose.ui.platform.LocalContext.current
    var graph by remember { mutableStateOf<Graph?>(null) }
    var frame by remember { mutableIntStateOf(0) }
    var scale by remember(focus) { mutableFloatStateOf(1f) }
    var pan by remember(focus) { mutableStateOf(Offset.Zero) }
    var picked by remember(focus) { mutableStateOf<JSONObject?>(null) }
    val pictures = remember { androidx.compose.runtime.mutableStateMapOf<String, androidx.compose.ui.graphics.ImageBitmap>() }
    androidx.activity.compose.BackHandler { if (picked != null) picked = null else onFocus("") }
    LaunchedEffect(focus, withCo, minShared) {
        val g = withContext(Dispatchers.Default) { buildFocus(d, mode, focus, withCo, minShared) }
        graph = g
        g ?: return@LaunchedEffect
        // the pictures: small copies (videos: the server's 160 px thumbnails)
        g.nodes.filter { it.img.isNotEmpty() && it.img !in pictures }.forEach { n ->
            launch {
                val url = app.api.abs(n.img) + if (n.kind == "video") "&w=320" else ""   // 4.6.0: sharp when zoomed in
                val req = coil.request.ImageRequest.Builder(context).data(url).size(320).allowHardware(false).build()
                val res = app.imageLoader.execute(req)
                res.drawable?.let { dr -> pictures[n.img] = ((dr as? android.graphics.drawable.BitmapDrawable)?.bitmap ?: dr.toBitmap(160, 160)).asImageBitmap() }
            }
        }
        for (step in 0 until 260) {
            withContext(Dispatchers.Default) { repeat(2) { layoutStep(g, 1f - step / 280f) } }
            frame++
        }
    }
    val text = rememberTextMeasurer()
    val labelColor = MaterialTheme.colorScheme.onSurface
    val lineColor = MaterialTheme.colorScheme.onSurfaceVariant
    val accent = MaterialTheme.colorScheme.primary
    val tile = MaterialTheme.colorScheme.surfaceVariant
    val g = graph
    val me = g?.nodes?.firstOrNull()
    Screen(
        title = me?.name ?: "Connections",
        subtitle = g?.let { "${it.videos.size} videos" + if (withCo) " · ${it.nodes.count { n -> n.kind == "dot" }} with them" else "" } ?: "",
        actions = {
            IconButton(onClick = { onFocus("") }) { Icon(Ic.Graph, "Everyone") }
            OverflowMenu(listOf(
                MenuItem(if (withCo) "Only their videos" else "Also who they're with", Ic.Users) { onWithCo(!withCo) },
                MenuItem("Back to the middle", Ic.Home) { pan = Offset.Zero; scale = 1f },
            ))
        },
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            if (g == null) { Loading(); return@Box }
            BoxWithConstraints(Modifier.fillMaxSize()) {
                val w = constraints.maxWidth.toFloat()
                val h = constraints.maxHeight.toFloat()
                // 4.6.0: pictures grow with the zoom as much as the spaces between them
                fun size(n: GNode): Float = when (n.kind) { "center" -> 46f; "video" -> 26f; else -> 18f } * scale
                Canvas(Modifier.fillMaxSize()
                    .pointerInput(g) { detectTransformGestures { _, p, zoom, _ -> scale = (scale * zoom).coerceIn(0.3f, 6f); pan += p } }
                    .pointerInput(g, scale, pan) {
                        detectTapGestures { tap ->
                            val hit = g.nodes.minByOrNull { n ->
                                val dx = w / 2 + pan.x + n.x * scale - tap.x; val dy = h / 2 + pan.y + n.y * scale - tap.y; dx * dx + dy * dy
                            } ?: return@detectTapGestures
                            val dx = w / 2 + pan.x + hit.x * scale - tap.x; val dy = h / 2 + pan.y + hit.y * scale - tap.y
                            if (sqrt(dx * dx + dy * dy) > size(hit) * 1.6f + 12f) { picked = null; return@detectTapGestures }
                            when (hit.kind) {
                                "video" -> picked = g.videos.firstOrNull { it.str("id") == hit.vid }
                                "dot" -> onFocus(hit.id)
                                else -> picked = null
                            }
                        }
                    }) {
                    frame.let { }
                    val cx = w / 2 + pan.x
                    val cy = h / 2 + pan.y
                    for (e in g.edges) {
                        val a = g.nodes[e.a]; val b = g.nodes[e.b]
                        drawLine(lineColor, Offset(cx + a.x * scale, cy + a.y * scale), Offset(cx + b.x * scale, cy + b.y * scale), strokeWidth = 1f, alpha = 0.35f)
                    }
                    for (n in g.nodes.asReversed()) {   // the middle one on top
                        val r = size(n)
                        val c = Offset(cx + n.x * scale, cy + n.y * scale)
                        val pic = pictures[n.img]
                        if (n.kind == "video") {
                            val rw = r * 1.78f; val rh = r
                            val tl = Offset(c.x - rw, c.y - rh)
                            val sz = androidx.compose.ui.geometry.Size(rw * 2, rh * 2)
                            if (pic != null) {
                                val src = cropTo(pic.width, pic.height, 16f / 9f)
                                drawImage(pic, srcOffset = src.first, srcSize = src.second, dstOffset = IntOffset(tl.x.roundToInt(), tl.y.roundToInt()),
                                    dstSize = androidx.compose.ui.unit.IntSize(sz.width.roundToInt(), sz.height.roundToInt()))
                            } else drawRect(tile, tl, sz)
                            if (picked?.str("id") == n.vid) drawRect(accent, tl, sz, style = Stroke(3f))
                        } else {
                            val color = if (mode == "tags") parseColor(app.shared.chipColor("tag")) else parseColor(app.shared.chipColor(n.gender))
                            if (pic != null) {
                                val clip = androidx.compose.ui.graphics.Path().apply { addOval(androidx.compose.ui.geometry.Rect(c, r)) }
                                clipPath(clip) {
                                    val src = cropTo(pic.width, pic.height, 1f)
                                    drawImage(pic, srcOffset = src.first, srcSize = src.second, dstOffset = IntOffset((c.x - r).roundToInt(), (c.y - r).roundToInt()),
                                        dstSize = androidx.compose.ui.unit.IntSize((r * 2).roundToInt(), (r * 2).roundToInt()))
                                }
                            } else drawCircle(color, r, c)
                            drawCircle(if (n.kind == "center") accent else color, r, c, style = Stroke(if (n.kind == "center") 4f else 2f))
                            if (n.kind == "center" || scale > 0.8f) {
                                val layout = text.measure(n.name, TextStyle(fontSize = if (n.kind == "center") 13.sp else 11.sp, color = labelColor))
                                drawText(layout, topLeft = Offset(c.x - layout.size.width / 2f, c.y + r + 3f))
                            }
                        }
                    }
                }
            }
            val v = picked
            Surface(Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(8.dp), shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.surfaceContainerHigh, shadowElevation = 6.dp) {
                if (v != null) Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                    // 4.6.0: the thumbnail, then its preview fading in and out
                    PreviewOver(v.str("thumb").ifEmpty { null }?.let { app.api.abs(it) }, app.api.preview(v.str("id")),
                        Modifier.size(width = 160.dp, height = 90.dp).clip(MaterialTheme.shapes.small), loop = false)
                    Column(Modifier.weight(1f).padding(horizontal = 10.dp)) {
                        Text(v.str("title"), style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Hint(listOf(v.str("creator"), v.str("length")).filter { it.isNotEmpty() }.joinToString(" · "))
                    }
                    TextButton(onClick = { nav.go(Route.Video(v.str("id"))) }) { Text("Open") }
                } else if (me != null) Column(Modifier.padding(14.dp)) {
                    val co = g.videos.flatMap { it.strs("cast") }.filter { it != focus }.groupingBy { it }.eachCount().entries.sortedByDescending { it.value }
                    val names = (if (mode == "tags") d.objs("tags") else d.objs("performers")).associate { it.str("id") to it.str("name") }
                    Hint("${me.videos} videos · with ${co.size} " + (if (mode == "tags") "tags" else "performers") + " · tap a video, or someone to put them in the middle")
                    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        co.take(25).forEach { (id, n) -> names[id]?.let { nm -> Chip("$nm $n") { onFocus(id) } } }
                    }
                    Row {
                        if (mode == "performers") TextButton(onClick = { nav.go(Route.Performer(me.name)) }) { Text("Profile") }
                        TextButton(onClick = { nav.go(Route.Library(mapOf((if (mode == "tags") "tags" else "performers") to listOf(me.name)), me.name)) }) { Text("In the library") }
                        TextButton(onClick = { onWithCo(!withCo) }) { Text(if (withCo) "Only their videos" else "Who they're with") }
                    }
                }
            }
        }
    }
}

/** The middle part of a picture with this width / height ratio (like object-fit: cover). */
private fun cropTo(w: Int, h: Int, ratio: Float): Pair<IntOffset, androidx.compose.ui.unit.IntSize> {
    return if (w.toFloat() / h > ratio) {
        val cw = (h * ratio).roundToInt(); IntOffset((w - cw) / 2, 0) to androidx.compose.ui.unit.IntSize(cw, h)
    } else {
        val ch = (w / ratio).roundToInt(); IntOffset(0, (h - ch) / 2) to androidx.compose.ui.unit.IntSize(w, ch)
    }
}

/**
 * Mosaic: the library (or a search) as an endless wall of posters going on in every direction;
 * drag or fling it, tap a poster for its video. Size, shape and titles: the account's (web My Settings -> Mosaic view).
 */
@Composable
fun MosaicScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val density = LocalDensity.current
    val ui = app.shared.ui
    var shuffle by keepState("shuffle") { ui.str("postersOrder") == "shuffle" }
    var size by keepState("size") { ui.int("postersSize", 300).coerceIn(120, 480) * 0.6f }
    var previewCell by remember { mutableStateOf<Pair<Int, Int>?>(null) }   // 4.6.0: the poster playing its preview
    val shape = ui.str("postersShape", "wide")
    val titles = ui.optBoolean("postersTitles", true)
    val load = rememberLoad("posters", shuffle) {
        app.api.get("/api/library/posters", "limit" to ui.int("postersMax", 2000).coerceIn(100, 5000), "shuffle" to shuffle, "sort_key" to app.shared.defaultSort, "sort_dir" to app.shared.defaultDir).objs("items")
    }
    val ox = remember { Animatable(0f) }
    val oy = remember { Animatable(0f) }
    val scope = rememberCoroutineScope()
    Screen(
        title = "Mosaic",
        actions = {
            IconButton(onClick = { size = (size * 0.8f).coerceAtLeast(70f) }) { Icon(Ic.Minus, "Smaller") }
            IconButton(onClick = { size = (size * 1.25f).coerceAtMost(400f) }) { Icon(Ic.Plus, "Bigger") }
            IconButton(onClick = { shuffle = !shuffle }) { Icon(Ic.Shuffle, "Shuffle", tint = if (shuffle) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface) }
        },
    ) { pad ->
        LoadView(load, Modifier.padding(pad).fillMaxSize()) { items ->
            if (items.isEmpty()) { Empty("No videos yet.", Ic.Posters); return@LoadView }
            val ratio = when (shape) { "poster" -> 2f / 3f; "square" -> 1f; else -> 16f / 9f }
            BoxWithConstraints(Modifier.fillMaxSize().background(Color.Black)
                .pointerInput(items) {
                    val tracker = VelocityTracker()
                    detectDragGestures(
                        onDragStart = { tracker.resetTracking(); scope.launch { ox.stop(); oy.stop() } },
                        onDragEnd = {
                            val v = tracker.calculateVelocity()
                            scope.launch { ox.animateDecay(v.x, exponentialDecay(0.6f)) }
                            scope.launch { oy.animateDecay(v.y, exponentialDecay(0.6f)) }
                        },
                    ) { change, drag ->
                        tracker.addPosition(change.uptimeMillis, change.position)
                        scope.launch { ox.snapTo(ox.value + drag.x); oy.snapTo(oy.value + drag.y) }
                    }
                }) {
                val tileW = with(density) { size.dp.toPx() }
                val tileH = tileW / ratio + if (titles) with(density) { 22.dp.toPx() } else 0f
                val gap = with(density) { 4.dp.toPx() }
                val cols = max(1, sqrt(items.size.toDouble()).roundToInt())
                val w = constraints.maxWidth.toFloat()
                val h = constraints.maxHeight.toFloat()
                // 4.5.0 (smoother): the wall moves as one layer (its offset is read while placing, not while
                // composing), and the tiles are composed again only when a row or column comes into view
                val firstCol by remember(tileW) { derivedStateOf { kotlin.math.floor(-ox.value / (tileW + gap)).toInt() - 1 } }
                val firstRow by remember(tileH) { derivedStateOf { kotlin.math.floor(-oy.value / (tileH + gap)).toInt() - 1 } }
                val nCols = (w / (tileW + gap)).toInt() + 3
                val nRows = (h / (tileH + gap)).toInt() + 3
                // a small copy of each thumbnail, just big enough (the server makes and keeps it)
                val thumbW = listOf(160, 240, 320, 480, 640).firstOrNull { it >= tileW } ?: 0
                // 4.6.0: a tap plays the poster's preview (looping) and a second tap opens it (My Settings -> Player ->
                // Mosaic); the preview stops when its poster leaves the screen
                LaunchedEffect(firstCol, firstRow, nCols, nRows) {
                    val cell = previewCell
                    if (cell != null && (cell.first !in firstCol + 1 until firstCol + nCols - 1 || cell.second !in firstRow + 1 until firstRow + nRows - 1)) previewCell = null
                }
                Box(Modifier.offset { IntOffset(ox.value.roundToInt(), oy.value.roundToInt()) }) {
                for (r in firstRow until firstRow + nRows) for (c in firstCol until firstCol + nCols) {
                    val idx = Math.floorMod(Math.floorMod(r, 100000) * cols + c, items.size)
                    val v = items[idx]
                    val x = c * (tileW + gap)
                    val y = r * (tileH + gap)
                    Column(Modifier.offset { IntOffset(x.roundToInt(), y.roundToInt()) }.size(with(density) { tileW.toDp() }, with(density) { tileH.toDp() })
                        .clip(MaterialTheme.shapes.small).clickable {
                            if (app.ui.mosaicTap == "open" || previewCell == (c to r)) { previewCell = null; nav.go(Route.Video(v.str("id"))) }
                            else previewCell = c to r
                        }) {
                        val thumb = if (v.optBoolean("thumbnail_path")) app.api.thumb(v.str("id"), v.str("thumbnail_updated_at"), thumbW) else null
                        Box(Modifier.fillMaxWidth().weight(1f)) {
                            if (previewCell == (c to r)) {
                                PreviewOver(thumb, app.api.preview(v.str("id")), Modifier.fillMaxSize(), loop = true, sound = app.ui.mosaicSound)
                                Box(Modifier.matchParentSize().border(2.dp, MaterialTheme.colorScheme.primary, MaterialTheme.shapes.small))
                            } else Thumb(thumb, Modifier.fillMaxSize())
                        }
                        if (titles) Text(v.str("title"), color = Color.White, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.fillMaxWidth().background(Color(0xFF111111)).padding(horizontal = 4.dp, vertical = 3.dp))
                    }
                }
                }
            }
        }
    }
}
