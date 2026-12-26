package com.pmvnexus.app.ui

// GENERATED from ui/src/components/Icon.vue by gen_icons.py (4.4.0): the web app's own icons, as
// Compose vectors (24 x 24, 2-wide round strokes; "fill" parts filled). Don't edit by hand.
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.unit.dp

private fun icon(name: String, vararg parts: Pair<String, Boolean>): ImageVector {
    val b = ImageVector.Builder(name = name, defaultWidth = 24.dp, defaultHeight = 24.dp, viewportWidth = 24f, viewportHeight = 24f)
    for ((d, filled) in parts) {
        if (filled) b.addPath(pathData = addPathNodes(d), fill = SolidColor(Color.Black))
        else b.addPath(pathData = addPathNodes(d), stroke = SolidColor(Color.Black), strokeLineWidth = 2f,
            strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round)
    }
    return b.build()
}

object Ic {
    val Library: ImageVector by lazy { icon("library", "M4.5,3h15a2.5,2.5 0 0 1 2.5,2.5v13a2.5,2.5 0 0 1 -2.5,2.5h-15a2.5,2.5 0 0 1 -2.5,-2.5v-13a2.5,2.5 0 0 1 2.5,-2.5z" to false, "M7 3v18M17 3v18M2 12h20M2 7.5h5M2 16.5h5M17 7.5h5M17 16.5h5" to false) }
    val Dice: ImageVector by lazy { icon("dice", "M7,3h10a4,4 0 0 1 4,4v10a4,4 0 0 1 -4,4h-10a4,4 0 0 1 -4,-4v-10a4,4 0 0 1 4,-4z" to false, "M7.2,8.5a1.3,1.3 0 1,0 2.6,0a1.3,1.3 0 1,0 -2.6,0z" to true, "M14.2,8.5a1.3,1.3 0 1,0 2.6,0a1.3,1.3 0 1,0 -2.6,0z" to true, "M10.7,12a1.3,1.3 0 1,0 2.6,0a1.3,1.3 0 1,0 -2.6,0z" to true, "M7.2,15.5a1.3,1.3 0 1,0 2.6,0a1.3,1.3 0 1,0 -2.6,0z" to true, "M14.2,15.5a1.3,1.3 0 1,0 2.6,0a1.3,1.3 0 1,0 -2.6,0z" to true) }
    val Tasks: ImageVector by lazy { icon("tasks", "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" to false, "m7 10 5 5 5-5" to false, "M12 15V3" to false) }
    val Admin: ImageVector by lazy { icon("admin", "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" to false, "m9 12 2 2 4-4" to false) }
    val Help: ImageVector by lazy { icon("help", "M2,12a10,10 0 1,0 20,0a10,10 0 1,0 -20,0z" to false, "M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3" to false, "M12 17h.01" to false) }
    val Plus: ImageVector by lazy { icon("plus", "M12 5v14M5 12h14" to false) }
    val Search: ImageVector by lazy { icon("search", "M3.5,11a7.5,7.5 0 1,0 15,0a7.5,7.5 0 1,0 -15,0z" to false, "m21 21-4.3-4.3" to false) }
    val Filter: ImageVector by lazy { icon("filter", "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6" to false) }
    val X: ImageVector by lazy { icon("x", "M18 6 6 18M6 6l12 12" to false) }
    val Left: ImageVector by lazy { icon("left", "m15 18-6-6 6-6" to false) }
    val Right: ImageVector by lazy { icon("right", "m9 18 6-6-6-6" to false) }
    val Back: ImageVector by lazy { icon("back", "m12 19-7-7 7-7" to false, "M19 12H5" to false) }
    val Grid: ImageVector by lazy { icon("grid", "M4.5,3h4a1.5,1.5 0 0 1 1.5,1.5v4a1.5,1.5 0 0 1 -1.5,1.5h-4a1.5,1.5 0 0 1 -1.5,-1.5v-4a1.5,1.5 0 0 1 1.5,-1.5z" to false, "M15.5,3h4a1.5,1.5 0 0 1 1.5,1.5v4a1.5,1.5 0 0 1 -1.5,1.5h-4a1.5,1.5 0 0 1 -1.5,-1.5v-4a1.5,1.5 0 0 1 1.5,-1.5z" to false, "M15.5,14h4a1.5,1.5 0 0 1 1.5,1.5v4a1.5,1.5 0 0 1 -1.5,1.5h-4a1.5,1.5 0 0 1 -1.5,-1.5v-4a1.5,1.5 0 0 1 1.5,-1.5z" to false, "M4.5,14h4a1.5,1.5 0 0 1 1.5,1.5v4a1.5,1.5 0 0 1 -1.5,1.5h-4a1.5,1.5 0 0 1 -1.5,-1.5v-4a1.5,1.5 0 0 1 1.5,-1.5z" to false) }
    val List: ImageVector by lazy { icon("list", "M4,4h4a1,1 0 0 1 1,1v3a1,1 0 0 1 -1,1h-4a1,1 0 0 1 -1,-1v-3a1,1 0 0 1 1,-1z" to false, "M4,15h4a1,1 0 0 1 1,1v3a1,1 0 0 1 -1,1h-4a1,1 0 0 1 -1,-1v-3a1,1 0 0 1 1,-1z" to false, "M13 6h8M13 9h5M13 17h8M13 20h5" to false) }
    val Table: ImageVector by lazy { icon("table", "M5,3h14a2,2 0 0 1 2,2v14a2,2 0 0 1 -2,2h-14a2,2 0 0 1 -2,-2v-14a2,2 0 0 1 2,-2z" to false, "M3 9h18M3 15h18M9 3v18" to false) }
    val SortAsc: ImageVector by lazy { icon("sortAsc", "m3 8 4-4 4 4" to false, "M7 4v16" to false, "M11 12h10M11 16h7M11 20h4" to false) }
    val SortDesc: ImageVector by lazy { icon("sortDesc", "m3 16 4 4 4-4" to false, "M7 20V4" to false, "M11 4h10M11 8h7M11 12h4" to false) }
    val Logout: ImageVector by lazy { icon("logout", "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" to false, "m16 17 5-5-5-5" to false, "M21 12H9" to false) }
    val External: ImageVector by lazy { icon("external", "M15 3h6v6" to false, "M10 14 21 3" to false, "M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" to false) }
    val Menu: ImageVector by lazy { icon("menu", "M4 6h16M4 12h16M4 18h16" to false) }
    val Sidebar: ImageVector by lazy { icon("sidebar", "M5,3h14a2,2 0 0 1 2,2v14a2,2 0 0 1 -2,2h-14a2,2 0 0 1 -2,-2v-14a2,2 0 0 1 2,-2z" to false, "M9 3v18" to false) }
    val Calendar: ImageVector by lazy { icon("calendar", "M5,4h14a2,2 0 0 1 2,2v14a2,2 0 0 1 -2,2h-14a2,2 0 0 1 -2,-2v-14a2,2 0 0 1 2,-2z" to false, "M16 2v4M8 2v4M3 10h18" to false) }
    val Chart: ImageVector by lazy { icon("chart", "M3 3v18h18" to false, "M7 15l4-4 3 3 5-6" to false) }
    val Archive: ImageVector by lazy { icon("archive", "M3,3h18a1,1 0 0 1 1,1v3a1,1 0 0 1 -1,1h-18a1,1 0 0 1 -1,-1v-3a1,1 0 0 1 1,-1z" to false, "M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8M10 12h4" to false) }
    val Server: ImageVector by lazy { icon("server", "M4,3h16a2,2 0 0 1 2,2v4a2,2 0 0 1 -2,2h-16a2,2 0 0 1 -2,-2v-4a2,2 0 0 1 2,-2z" to false, "M4,13h16a2,2 0 0 1 2,2v4a2,2 0 0 1 -2,2h-16a2,2 0 0 1 -2,-2v-4a2,2 0 0 1 2,-2z" to false, "M6 7h.01M6 17h.01" to false) }
    val Chevron: ImageVector by lazy { icon("chevron", "m6 9 6 6 6-6" to false) }
    val ToTop: ImageVector by lazy { icon("to-top", "M5 3h14" to false, "m6 13 6-6 6 6M12 7v14" to false) }
    val ToBottom: ImageVector by lazy { icon("to-bottom", "M5 21h14" to false, "m6 11 6 6 6-6M12 17V3" to false) }
    val ArrowUp: ImageVector by lazy { icon("arrow-up", "m5 12 7-7 7 7M12 5v15" to false) }
    val ArrowDown: ImageVector by lazy { icon("arrow-down", "m5 12 7 7 7-7M12 19V4" to false) }
    val Music: ImageVector by lazy { icon("music", "M9 18V5l12-2v13" to false, "M3,18a3,3 0 1,0 6,0a3,3 0 1,0 -6,0z" to false, "M15,16a3,3 0 1,0 6,0a3,3 0 1,0 -6,0z" to false) }
    val Lock: ImageVector by lazy { icon("lock", "M6,11h12a2,2 0 0 1 2,2v6a2,2 0 0 1 -2,2h-12a2,2 0 0 1 -2,-2v-6a2,2 0 0 1 2,-2z" to false, "M8 11V7a4 4 0 0 1 8 0v4" to false) }
    val Stop: ImageVector by lazy { icon("stop", "M7,5h10a2,2 0 0 1 2,2v10a2,2 0 0 1 -2,2h-10a2,2 0 0 1 -2,-2v-10a2,2 0 0 1 2,-2z" to false) }
    val Bell: ImageVector by lazy { icon("bell", "M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" to false, "M10.3 21a1.94 1.94 0 0 0 3.4 0" to false) }
    val Disk: ImageVector by lazy { icon("disk", "M22 12H2" to false, "M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" to false, "M6 16h.01M10 16h.01" to false) }
    val Upload: ImageVector by lazy { icon("upload", "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" to false, "m17 8-5-5-5 5M12 3v12" to false) }
    val Playlist: ImageVector by lazy { icon("playlist", "M3 6h13M3 12h13M3 18h8" to false, "M16 15.5v6l5-3z" to true) }
    val Shuffle: ImageVector by lazy { icon("shuffle", "M16 3h5v5M4 20 21 3M21 16v5h-5M15 15l6 6M4 4l5 5" to false) }
    val SkipNext: ImageVector by lazy { icon("skipNext", "m5 4 10 8-10 8z" to true, "M19 5v14" to false) }
    val SkipPrev: ImageVector by lazy { icon("skipPrev", "m19 20-10-8 10-8z" to true, "M5 19V5" to false) }
    val Expand: ImageVector by lazy { icon("expand", "M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7" to false) }
    val Drag: ImageVector by lazy { icon("drag", "M7.8,6a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true, "M13.8,6a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true, "M7.8,12a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true, "M13.8,12a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true, "M7.8,18a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true, "M13.8,18a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true) }
    val User: ImageVector by lazy { icon("user", "M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" to false, "M8,7a4,4 0 1,0 8,0a4,4 0 1,0 -8,0z" to false) }
    val Palette: ImageVector by lazy { icon("palette", "M12.3,6.5a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true, "M16.3,10.5a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true, "M7.3,7.5a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true, "M5.3,12.5a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true, "M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.9 0 1.6-.7 1.6-1.6 0-.4-.2-.8-.4-1.1-.3-.3-.4-.7-.4-1.1 0-.9.7-1.6 1.6-1.6H16c3.1 0 5.6-2.5 5.6-5.6C21.6 6 17.3 2 12 2z" to false) }
    val Play: ImageVector by lazy { icon("play", "m7 4 13 8-13 8z" to false) }
    val Bookmark: ImageVector by lazy { icon("bookmark", "M6 3h12v18l-6-4-6 4z" to false) }
    val Heart: ImageVector by lazy { icon("heart", "M19 14c1.5-1.5 3-3.2 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.8 0-3 .5-4.5 2-1.5-1.5-2.7-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4 3 5.5l7 7z" to false) }
    val Pause: ImageVector by lazy { icon("pause", "M7,4h2a1,1 0 0 1 1,1v14a1,1 0 0 1 -1,1h-2a1,1 0 0 1 -1,-1v-14a1,1 0 0 1 1,-1z" to false, "M15,4h2a1,1 0 0 1 1,1v14a1,1 0 0 1 -1,1h-2a1,1 0 0 1 -1,-1v-14a1,1 0 0 1 1,-1z" to false) }
    val Volume: ImageVector by lazy { icon("volume", "M11 5 6 9H2v6h4l5 4z" to false, "M15.5 8.5a5 5 0 0 1 0 7" to false, "M19 5a10 10 0 0 1 0 14" to false) }
    val Repeat: ImageVector by lazy { icon("repeat", "m17 2 4 4-4 4" to false, "M3 11v-1a4 4 0 0 1 4-4h14" to false, "m7 22-4-4 4-4" to false, "M21 13v1a4 4 0 0 1-4 4H3" to false) }
    val Check: ImageVector by lazy { icon("check", "M20 6 9 17l-5-5" to false) }
    val Edit: ImageVector by lazy { icon("edit", "M12 20h9" to false, "M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" to false) }
    val Image: ImageVector by lazy { icon("image", "M5,3h14a2,2 0 0 1 2,2v14a2,2 0 0 1 -2,2h-14a2,2 0 0 1 -2,-2v-14a2,2 0 0 1 2,-2z" to false, "M7,9a2,2 0 1,0 4,0a2,2 0 1,0 -4,0z" to false, "m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21" to false) }
    val Wrench: ImageVector by lazy { icon("wrench", "M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9z" to false) }
    val Cpu: ImageVector by lazy { icon("cpu", "M7,5h10a2,2 0 0 1 2,2v10a2,2 0 0 1 -2,2h-10a2,2 0 0 1 -2,-2v-10a2,2 0 0 1 2,-2z" to false, "M9,9h6v6h-6z" to false, "M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3" to false) }
    val Radar: ImageVector by lazy { icon("radar", "M3,12a9,9 0 1,0 18,0a9,9 0 1,0 -18,0z" to false, "M7,12a5,5 0 1,0 10,0a5,5 0 1,0 -10,0z" to false, "M12 12 19 5" to false, "M10.8,12a1.2,1.2 0 1,0 2.4,0a1.2,1.2 0 1,0 -2.4,0z" to true) }
    val Posters: ImageVector by lazy { icon("posters", "M3.5,3h3a1,1 0 0 1 1,1v5.5a1,1 0 0 1 -1,1h-3a1,1 0 0 1 -1,-1v-5.5a1,1 0 0 1 1,-1z" to false, "M10.5,3h3a1,1 0 0 1 1,1v5.5a1,1 0 0 1 -1,1h-3a1,1 0 0 1 -1,-1v-5.5a1,1 0 0 1 1,-1z" to false, "M17.5,3h3a1,1 0 0 1 1,1v5.5a1,1 0 0 1 -1,1h-3a1,1 0 0 1 -1,-1v-5.5a1,1 0 0 1 1,-1z" to false, "M3.5,13.5h3a1,1 0 0 1 1,1v5.5a1,1 0 0 1 -1,1h-3a1,1 0 0 1 -1,-1v-5.5a1,1 0 0 1 1,-1z" to false, "M10.5,13.5h3a1,1 0 0 1 1,1v5.5a1,1 0 0 1 -1,1h-3a1,1 0 0 1 -1,-1v-5.5a1,1 0 0 1 1,-1z" to false, "M17.5,13.5h3a1,1 0 0 1 1,1v5.5a1,1 0 0 1 -1,1h-3a1,1 0 0 1 -1,-1v-5.5a1,1 0 0 1 1,-1z" to false) }
    val Share: ImageVector by lazy { icon("share", "M15,5a3,3 0 1,0 6,0a3,3 0 1,0 -6,0z" to false, "M3,12a3,3 0 1,0 6,0a3,3 0 1,0 -6,0z" to false, "M15,19a3,3 0 1,0 6,0a3,3 0 1,0 -6,0z" to false, "m8.6 13.5 6.8 4M15.4 6.5l-6.8 4" to false) }
    val Trash: ImageVector by lazy { icon("trash", "M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" to false) }
    val Logs: ImageVector by lazy { icon("logs", "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" to false, "M14 2v6h6M8 13h8M8 17h8M8 9h2" to false) }
    val Tag: ImageVector by lazy { icon("tag", "M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z" to false, "M6,7.5a1.5,1.5 0 1,0 3,0a1.5,1.5 0 1,0 -3,0z" to false) }
    val Copy: ImageVector by lazy { icon("copy", "M10,8h9a2,2 0 0 1 2,2v9a2,2 0 0 1 -2,2h-9a2,2 0 0 1 -2,-2v-9a2,2 0 0 1 2,-2z" to false, "M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3" to false) }
    val Download: ImageVector by lazy { icon("download", "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" to false, "m7 10 5 5 5-5M12 15V3" to false) }
    val Tool: ImageVector by lazy { icon("tool", "M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" to false) }
    val More: ImageVector by lazy { icon("more", "M10.4,5a1.6,1.6 0 1,0 3.2,0a1.6,1.6 0 1,0 -3.2,0z" to true, "M10.4,12a1.6,1.6 0 1,0 3.2,0a1.6,1.6 0 1,0 -3.2,0z" to true, "M10.4,19a1.6,1.6 0 1,0 3.2,0a1.6,1.6 0 1,0 -3.2,0z" to true) }
    val Settings: ImageVector by lazy { icon("settings", "M12.2 2h-.4a2 2 0 0 0-2 2v.2a2 2 0 0 1-1 1.7l-.4.3a2 2 0 0 1-2 0l-.2-.1a2 2 0 0 0-2.7.7l-.2.4a2 2 0 0 0 .7 2.7l.2.1a2 2 0 0 1 1 1.7v.5a2 2 0 0 1-1 1.7l-.2.1a2 2 0 0 0-.7 2.7l.2.4a2 2 0 0 0 2.7.7l.2-.1a2 2 0 0 1 2 0l.4.3a2 2 0 0 1 1 1.7v.2a2 2 0 0 0 2 2h.4a2 2 0 0 0 2-2v-.2a2 2 0 0 1 1-1.7l.4-.3a2 2 0 0 1 2 0l.2.1a2 2 0 0 0 2.7-.7l.2-.4a2 2 0 0 0-.7-2.7l-.2-.1a2 2 0 0 1-1-1.7v-.5a2 2 0 0 1 1-1.7l.2-.1a2 2 0 0 0 .7-2.7l-.2-.4a2 2 0 0 0-2.7-.7l-.2.1a2 2 0 0 1-2 0l-.4-.3a2 2 0 0 1-1-1.7V4a2 2 0 0 0-2-2z" to false, "M9,12a3,3 0 1,0 6,0a3,3 0 1,0 -6,0z" to false) }
    val Eye: ImageVector by lazy { icon("eye", "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" to false, "M9,12a3,3 0 1,0 6,0a3,3 0 1,0 -6,0z" to false) }
    val Cast: ImageVector by lazy { icon("cast", "M2 16a6 6 0 0 1 6 6M2 12a10 10 0 0 1 10 10M2 8V6a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-6" to false, "M2 20h.01" to false) }
    val Star: ImageVector by lazy { icon("star", "m12 2 3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z" to false) }
    val Info: ImageVector by lazy { icon("info", "M2,12a10,10 0 1,0 20,0a10,10 0 1,0 -20,0z" to false, "M12 16v-4M12 8h.01" to false) }
    val Users: ImageVector by lazy { icon("users", "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" to false, "M5,7a4,4 0 1,0 8,0a4,4 0 1,0 -8,0z" to false, "M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" to false) }
    val Pip: ImageVector by lazy { icon("pip", "M4,4h16a2,2 0 0 1 2,2v12a2,2 0 0 1 -2,2h-16a2,2 0 0 1 -2,-2v-12a2,2 0 0 1 2,-2z" to false, "M13,12h5a1,1 0 0 1 1,1v3a1,1 0 0 1 -1,1h-5a1,1 0 0 1 -1,-1v-3a1,1 0 0 1 1,-1z" to false) }
    val Speed: ImageVector by lazy { icon("speed", "m12 14 4-4" to false, "M3.3 19a10 10 0 1 1 17.4 0" to false) }
    val Film: ImageVector by lazy { icon("film", "M4.5,2h15a2.5,2.5 0 0 1 2.5,2.5v15a2.5,2.5 0 0 1 -2.5,2.5h-15a2.5,2.5 0 0 1 -2.5,-2.5v-15a2.5,2.5 0 0 1 2.5,-2.5z" to false, "M7 2v20M17 2v20M2 12h20M2 7h5M2 17h5M17 17h5M17 7h5" to false) }
    val Home: ImageVector by lazy { icon("home", "m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" to false, "M9 22V12h6v10" to false) }
    val Folder: ImageVector by lazy { icon("folder", "M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.7-.9l-.8-1.2A2 2 0 0 0 7.9 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z" to false) }
    val Key: ImageVector by lazy { icon("key", "M2,15.5a5.5,5.5 0 1,0 11,0a5.5,5.5 0 1,0 -11,0z" to false, "m21 2-9.6 9.6M15.5 7.5l3 3L22 7l-3-3" to false) }
    val Graph: ImageVector by lazy { icon("graph", "M2.5,6a2.5,2.5 0 1,0 5,0a2.5,2.5 0 1,0 -5,0z" to false, "M16.5,6a2.5,2.5 0 1,0 5,0a2.5,2.5 0 1,0 -5,0z" to false, "M9.5,18a2.5,2.5 0 1,0 5,0a2.5,2.5 0 1,0 -5,0z" to false, "M7.2 7.2l3.6 8.6M16.8 7.2l-3.6 8.6M7.5 6h9" to false) }
    val Face: ImageVector by lazy { icon("face", "M2,12a10,10 0 1,0 20,0a10,10 0 1,0 -20,0z" to false, "M8 14s1.5 2 4 2 4-2 4-2" to false, "M9 9h.01M15 9h.01" to false) }
    val Monitor: ImageVector by lazy { icon("monitor", "M4,3h16a2,2 0 0 1 2,2v10a2,2 0 0 1 -2,2h-16a2,2 0 0 1 -2,-2v-10a2,2 0 0 1 2,-2z" to false, "M8 21h8M12 17v4" to false) }
    val Clock: ImageVector by lazy { icon("clock", "M2,12a10,10 0 1,0 20,0a10,10 0 1,0 -20,0z" to false, "M12 6v6l4 2" to false) }
    val Link: ImageVector by lazy { icon("link", "M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7" to false, "M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7" to false) }
    val Refresh: ImageVector by lazy { icon("refresh", "M21 12a9 9 0 1 1-2.6-6.4L21 8" to false, "M21 3v5h-5" to false) }
    val Sun: ImageVector by lazy { icon("sun", "M8,12a4,4 0 1,0 8,0a4,4 0 1,0 -8,0z" to false, "M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" to false) }
    val Mute: ImageVector by lazy { icon("mute", "M11 5 6 9H2v6h4l5 4z" to false, "m23 9-6 6M17 9l6 6" to false) }
    val Fullscreen: ImageVector by lazy { icon("fullscreen", "M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3" to false) }
    val Minus: ImageVector by lazy { icon("minus", "M5 12h14" to false) }
    val EyeOff: ImageVector by lazy { icon("eye-off", "M9.9 4.2A10 10 0 0 1 12 4c6.5 0 10 8 10 8a17 17 0 0 1-2.2 3.2M6.6 6.6A17 17 0 0 0 2 12s3.5 8 10 8a10 10 0 0 0 5.4-1.6" to false, "M2 2l20 20" to false) }
}
