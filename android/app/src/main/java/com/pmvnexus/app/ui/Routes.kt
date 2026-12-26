package com.pmvnexus.app.ui

import androidx.compose.ui.graphics.vector.ImageVector
import com.pmvnexus.app.Session

/** What the player plays: a video on the server (streamed) or one saved on this device. */
data class PlayItem(
    val id: String,
    val title: String,
    val uri: String,
    val online: Boolean,
    val startMs: Long,
    /** The next videos (a playlist, the related ones): ids, played after this one when autoplay is on. */
    val queue: List<String> = emptyList(),
    /** 4.6.0: the playlist the queue comes from (empty: related videos). */
    val queueName: String = "",
    /** Where you stop is saved (a library video; not a Radar video). */
    val track: Boolean = true,
    /** An HLS stream (the Radar's, or one the server converts while you watch). */
    val hls: Boolean = false,
    /** The server's converting-while-you-watch session (ended when the video stops). */
    val liveSession: String = "",
    /** 4.5.0: the device's playlist this video is part of (videos saved here, in order): played one after another. */
    val playlist: List<PlayItem> = emptyList(),
)

/** 4.4.0: every page of the app. */
sealed interface Route {
    /** query: the library's filters ("tags" -> [..], "search" -> [".."], ...); title: what the bar says. */
    data class Library(val query: Map<String, List<String>> = emptyMap(), val title: String = "") : Route
    /** 4.6.0: queueName = the playlist being played (its queue shows on the page); empty = related videos. */
    data class Video(val id: String, val startAt: Double? = null, val queue: List<String> = emptyList(), val queueName: String = "") : Route
    data object Performers : Route
    data class Performer(val name: String) : Route
    data object Playlists : Route
    data class Playlist(val id: String) : Route
    data object Radar : Route
    data object RadarWatch : Route
    data object Connections : Route
    data object Mosaic : Route
    data object Playing : Route
    data object Downloads : Route
    data object Add : Route
    data object Upload : Route
    data object Tasks : Route
    data object Notifications : Route
    data object MySettings : Route
    data class Help(val tab: String = "guide") : Route
    data object Management : Route
    /** A Management page: users, duplicates, names, songs, faces, maintenance, scheduler, backups, monitoring, stats, logs, tools. */
    data class Admin(val tab: String) : Route
    data class ServerSettings(val tab: String = "") : Route
    data object SetupWizard : Route
    /** 4.5.0: updates of the app itself. */
    data object Updates : Route
    data class Player(val item: PlayItem) : Route
}

/** A place in the menu / bottom bar. */
class Place(val key: String, val label: String, val icon: ImageVector, val allowed: (Session) -> Boolean, val route: () -> Route?)

/** The Management pages (the web's lib/portalTabs.js), with who may open them. */
class AdminTab(val key: String, val label: String, val icon: ImageVector, val allowed: (Session) -> Boolean)

object Places {
    val adminTabs = listOf(
        AdminTab("users", "Users", Ic.Users) { it.isAdmin },
        AdminTab("duplicates", "Duplicates", Ic.Copy) { it.can("duplicates.manage") },
        AdminTab("names", "Names", Ic.Tag) { it.can("names.manage") },
        AdminTab("songs", "Songs", Ic.Music) { it.can("songs.manage") },
        AdminTab("faces", "Faces", Ic.Face) { it.can("performers.manage") },
        AdminTab("maintenance", "Maintenance", Ic.Wrench) { it.canAny("settings.manage", "maintenance.run", "performers.manage", "videos.maintain") },
        AdminTab("scheduler", "Scheduler", Ic.Calendar) { it.can("settings.manage") },
        AdminTab("backups", "Backups", Ic.Archive) { it.can("settings.manage") },
        AdminTab("monitoring", "Monitoring", Ic.Monitor) { it.can("stats.view") },
        AdminTab("stats", "Stats", Ic.Chart) { it.can("stats.view") },
        AdminTab("logs", "Logs", Ic.Logs) { it.can("logs.view") },
        AdminTab("tools", "Tools", Ic.Tool) { it.can("settings.manage") },
    )

    /** Every place, in the app's order (My Settings -> Layout reorders and hides them). */
    val all = listOf(
        Place("library", "Library", Ic.Library, { it.can("library.view") }) { Route.Library() },
        Place("discover", "Discover", Ic.Dice, { it.can("library.view") }) { null },   // picks a random video
        Place("playlists", "Playlists", Ic.Playlist, { it.can("library.view") }) { Route.Playlists },
        Place("performers", "Performers", Ic.User, { it.can("library.view") }) { Route.Performers },
        Place("connections", "Connections", Ic.Graph, { it.can("library.view") }) { Route.Connections },
        Place("mosaic", "Mosaic", Ic.Posters, { it.can("library.view") }) { Route.Mosaic },
        Place("radar", "Radar", Ic.Radar, { it.can("radar.view") }) { Route.Radar },
        Place("playing", "Currently Playing", Ic.Play, { it.can("live.view") }) { Route.Playing },
        Place("downloads", "Downloads", Ic.Download, { true }) { Route.Downloads },
        Place("add", "Add videos", Ic.Plus, { it.can("videos.add") }) { Route.Add },
        Place("upload", "Upload", Ic.Upload, { it.can("videos.upload") }) { Route.Upload },
        Place("tasks", "Tasks", Ic.Tasks, { it.can("tasks.view") }) { Route.Tasks },
        Place("notifications", "Notifications", Ic.Bell, { true }) { Route.Notifications },
        Place("management", "Management", Ic.Admin, { s -> adminTabs.any { it.allowed(s) } }) { Route.Management },
        Place("server", "Server Settings", Ic.Server, { it.isAdmin }) { Route.ServerSettings() },
        Place("settings", "My Settings", Ic.Settings, { true }) { Route.MySettings },
        Place("updates", "App updates", Ic.Refresh, { true }) { Route.Updates },
        Place("help", "Help", Ic.Help, { true }) { Route.Help() },
    )
    /** Only in the bottom bar: opens the menu. */
    val more = Place("more", "More", Ic.Menu, { true }) { null }

    fun byKey(key: String): Place? = if (key == "more") more else all.firstOrNull { it.key == key }

    /** The menu as you ordered it, without hidden places and what you may not open. */
    fun menu(session: Session, order: List<String>, hidden: List<String>): List<Place> {
        val ordered = order.mapNotNull { k -> all.firstOrNull { it.key == k } } + all.filter { it.key !in order }
        return ordered.filter { it.key !in hidden && it.allowed(session) }
    }
}
