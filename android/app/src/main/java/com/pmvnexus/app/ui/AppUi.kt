package com.pmvnexus.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationDrawerItem
import androidx.compose.material3.NavigationDrawerItemDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.MainActivity
import com.pmvnexus.app.NexusApp
import com.pmvnexus.app.str
import kotlinx.coroutines.launch

/** 4.4.0: the app's frame: sign-in and lock, the menu, the bottom bar, the mini-player and the pages. */
@Composable
fun AppUi(app: NexusApp, activity: MainActivity) {
    val locked by activity.locked
    val pip by activity.inPip
    // bumped when the session changes (signed in / out)
    var session by remember { mutableStateOf(0) }
    var askSignIn by remember { mutableStateOf(false) }
    var checked by remember { mutableStateOf(false) }
    val signedIn = app.prefs.signedIn && session >= 0
    val offline = !signedIn && app.downloads.items.isNotEmpty()

    LaunchedEffect(session) {
        if (app.prefs.signedIn) {
            try {
                if (!app.session.refresh()) app.prefs.signedIn = false
            } catch (_: Exception) { /* server unreachable: work offline with what's here */ }
            if (app.session.user != null) {
                app.session.loadSummary()
                app.shared.load()
                app.session.loadBadges()
            }
        }
        checked = true
    }

    CompositionLocalProvider(LocalApp provides app) {
        Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
            when {
                pip -> PlayerSurface(Modifier.fillMaxSize(), controls = false)
                locked -> LockScreen(app, activity) { activity.locked.value = false }
                askSignIn || app.prefs.server.isEmpty() || (!signedIn && !offline) -> SignInScreen(
                    app = app,
                    onCancel = if (offline || signedIn) ({ askSignIn = false }) else null,
                    onSignedIn = { askSignIn = false; app.session.clear(); session++ },
                )
                !checked -> Loading()
                app.session.user == null && signedIn -> OfflineShell(app, onSignIn = { askSignIn = true }, onRetry = { session++ })
                !signedIn -> OfflineShell(app, onSignIn = { askSignIn = true }, onRetry = { session++ })
                else -> key(session) { Shell(app, onSignedOut = { app.playback.stop(); app.session.clear(); session++ }) }
            }
            if (app.playback.askStillThere && !locked) StillThereDialog(app)
        }
    }
}

/** Not signed in (or the server can't be reached) but with downloads: just those. */
@Composable
private fun OfflineShell(app: NexusApp, onSignIn: () -> Unit, onRetry: () -> Unit) {
    val nav = remember { Nav(Route.Downloads) }
    CompositionLocalProvider(LocalNav provides nav, LocalShell provides Shell { onSignIn() }) {
        val entry = nav.top
        CompositionLocalProvider(LocalEntry provides entry) {
            when (val r = entry.route) {
                is Route.Player -> PlayerScreen(r.item)
                else -> DownloadsScreen(offline = true, onSignIn = onSignIn, onRetry = onRetry)
            }
        }
        BackHandler(enabled = nav.stack.size > 1) { nav.back() }
    }
}

@Composable
private fun Shell(app: NexusApp, onSignedOut: () -> Unit) {
    val context = LocalContext.current
    val tv = remember { isTv(context) }
    val prefs = app.ui
    val start = remember {
        Places.byKey(prefs.startScreen)?.takeIf { it.allowed(app.session) }?.route?.invoke() ?: Route.Library()
    }
    val nav = remember { Nav(start) }
    val drawer = rememberDrawerState(DrawerValue.Closed)
    val scope = rememberCoroutineScope()
    val holder = rememberSaveableStateHolder()
    val seen = remember { HashSet<Long>() }

    // keep the saved state of pages that are gone small
    LaunchedEffect(nav.stack.size) {
        val live = nav.stack.map { it.id }.toSet()
        seen.filter { it !in live }.forEach { holder.removeState(it); seen.remove(it) }
    }
    // 4.5.0: looks for an update of the app when it's time (My Settings -> App updates); says so once per version
    LaunchedEffect(Unit) {
        app.updater.checkIfDue()
        app.updater.offered()?.let { r ->
            if (app.ui.updateToldFor != r.version) { app.ui.updateToldFor = r.version; context.toast("PMV Nexus ${r.version} is available: menu → App updates", long = true) }
        }
    }
    // autoplay: the page of the next video
    LaunchedEffect(Unit) {
        app.playback.onNext = { id ->
            val q = app.playback.current?.queue.orEmpty()
            nav.replace(Route.Video(id, queue = q.drop(1), queueName = app.playback.current?.queueName.orEmpty()))
        }
    }

    // 4.4.0: an address shared to the app: added to the library
    val sharedUrl by activityShared()
    LaunchedEffect(sharedUrl) {
        val u = sharedUrl ?: return@LaunchedEffect
        (context as? MainActivity)?.shared?.value = null
        if (!app.session.can("videos.add")) { context.toast("You may not add videos"); return@LaunchedEffect }
        try {
            val r = app.api.post("/api/library", com.pmvnexus.app.jo("url" to u))
            context.toast(if (r.str("outcome") == "exists") "Already in the library" else "Added — downloading")
        } catch (e: Exception) { context.toast(errorText(e), long = true) }
    }

    fun openPlace(p: Place) {
        scope.launch { drawer.close() }
        if (p.key == "discover") {
            nav.top.task(context) {
                val pick = app.api.post("/api/library/discover")
                if (pick.optBoolean("reset")) context.toast("You've seen every video — starting a new round")
                nav.go(Route.Video(pick.str("id")))
            }
            return
        }
        if (p.key == "more") { scope.launch { drawer.open() }; return }
        p.route()?.let { nav.root(it) }
    }

    val menu = Places.menu(app.session, prefs.menuOrder, prefs.menuHidden)
    val top = nav.top.route
    val full = top is Route.Player
    val showBar = !tv && prefs.bottomBar && !full
    val bar = prefs.barItems.mapNotNull { Places.byKey(it) }.filter { it.allowed(app.session) }
    val tasks = app.session.summary?.optJSONObject("tasks")
    val taskCount = (tasks?.optInt("active_total") ?: 0) + (tasks?.optInt("queued_total") ?: 0)
    var askSignOut by remember { mutableStateOf(false) }
    if (askSignOut) SignOutDialog(onDismiss = { askSignOut = false }, onSignedOut = onSignedOut)
    // 4.5.0: videos being played right now (Currently Playing) and an update of the app waiting
    val playingCount = app.session.summary?.optInt("playing") ?: 0
    val update = app.updater.offered()
    fun badgeOf(key: String): String = when {
        key == "tasks" && taskCount > 0 -> taskCount.toString()
        key == "playing" && playingCount > 0 -> playingCount.toString()
        key == "updates" && update != null -> "New"
        else -> ""
    }

    CompositionLocalProvider(LocalNav provides nav, LocalShell provides Shell { scope.launch { drawer.open() } }) {
        ModalNavigationDrawer(
            drawerState = drawer,
            gesturesEnabled = !full,
            drawerContent = {
                ModalDrawerSheet(drawerContainerColor = MaterialTheme.colorScheme.surface) {
                    Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 8.dp)) {
                        Text("PMV Nexus", style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.primary,
                            modifier = Modifier.padding(start = 16.dp, top = 12.dp))
                        Text(listOf(app.session.username, app.live.host.ifEmpty { app.prefs.server.removePrefix("http://").removePrefix("https://") })
                            .filter { it.isNotEmpty() }.joinToString(" · "),
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(start = 16.dp, bottom = 12.dp))
                        menu.forEach { p ->
                            val badge = badgeOf(p.key)
                            NavigationDrawerItem(
                                label = { Text(p.label) },
                                icon = { Icon(p.icon, null) },
                                badge = if (badge.isEmpty()) null else ({ Text(badge) }),
                                selected = isPlace(top, p.key),
                                onClick = { openPlace(p) },
                                colors = NavigationDrawerItemDefaults.colors(unselectedContainerColor = MaterialTheme.colorScheme.surface),
                            )
                        }
                        Spacer(Modifier.size(12.dp))
                        NavigationDrawerItem(label = { Text("Sign out") }, icon = { Icon(Ic.Logout, null) }, selected = false, onClick = {
                            scope.launch { drawer.close(); askSignOut = true }
                        })
                        Spacer(Modifier.size(24.dp))
                    }
                }
            },
        ) {
            Column(Modifier.fillMaxSize()) {
                Box(Modifier.weight(1f).fillMaxWidth()) {
                    val entry = nav.top
                    seen.add(entry.id)
                    CompositionLocalProvider(LocalEntry provides entry) {
                        holder.SaveableStateProvider(entry.id) { Page(entry.route, onSignedOut) }
                    }
                }
                if (app.playback.showMini && !full) MiniPlayer()
                if (showBar && bar.isNotEmpty()) {
                    NavigationBar(containerColor = MaterialTheme.colorScheme.surface, tonalElevation = 0.dp) {
                        bar.forEach { p ->
                            NavigationBarItem(
                                selected = isPlace(top, p.key),
                                onClick = { openPlace(p) },
                                icon = {
                                    val b = badgeOf(p.key).ifEmpty { if (p.key == "more" && update != null) "•" else "" }
                                    if (b.isEmpty()) Icon(p.icon, null)
                                    else androidx.compose.material3.BadgedBox(badge = { androidx.compose.material3.Badge { Text(b) } }) { Icon(p.icon, null) }
                                },
                                label = { FitText(p.label) },   // 4.5.0: smaller letters instead of "Connecti…"
                            )
                        }
                    }
                }
            }
        }
        BackHandler(enabled = drawer.isOpen) { scope.launch { drawer.close() } }
        BackHandler(enabled = !drawer.isOpen && nav.stack.size > 1) { nav.back() }
    }
}

@Composable
private fun activityShared(): androidx.compose.runtime.State<String?> {
    val activity = LocalContext.current as? MainActivity
    return activity?.shared ?: remember { mutableStateOf(null) }
}

private fun isPlace(route: Route, key: String): Boolean = when (key) {
    "library" -> route is Route.Library
    "playlists" -> route is Route.Playlists || route is Route.Playlist
    "performers" -> route is Route.Performers || route is Route.Performer
    "connections" -> route is Route.Connections
    "mosaic" -> route is Route.Mosaic
    "radar" -> route is Route.Radar || route is Route.RadarWatch
    "playing" -> route is Route.Playing
    "downloads" -> route is Route.Downloads
    "add" -> route is Route.Add
    "upload" -> route is Route.Upload
    "tasks" -> route is Route.Tasks
    "notifications" -> route is Route.Notifications
    "management" -> route is Route.Management || route is Route.Admin
    "server" -> route is Route.ServerSettings || route is Route.SetupWizard
    "settings" -> route is Route.MySettings
    "help" -> route is Route.Help
    "updates" -> route is Route.Updates
    else -> false
}

@Composable
private fun Page(route: Route, onSignedOut: () -> Unit) {
    when (route) {
        is Route.Library -> LibraryScreen(route)
        is Route.Video -> VideoScreen(route)
        Route.Performers -> PerformersScreen()
        is Route.Performer -> PerformerScreen(route.name)
        Route.Playlists -> PlaylistsScreen()
        is Route.Playlist -> PlaylistScreen(route.id)
        Route.Radar -> RadarScreen()
        Route.RadarWatch -> RadarWatchScreen()
        Route.Connections -> ConnectionsScreen()
        Route.Mosaic -> MosaicScreen()
        Route.Playing -> PlayingScreen()
        Route.Downloads -> DownloadsScreen(offline = false, onSignIn = {}, onRetry = {})
        Route.Add -> AddScreen()
        Route.Upload -> UploadScreen()
        Route.Tasks -> TasksScreen()
        Route.Notifications -> NotificationsScreen()
        Route.MySettings -> MySettingsScreen(onSignedOut)
        is Route.Help -> HelpScreen(route.tab)
        Route.Management -> ManagementScreen()
        is Route.Admin -> AdminScreen(route.tab)
        is Route.ServerSettings -> ServerSettingsScreen(route.tab)
        Route.SetupWizard -> SetupWizardScreen()
        Route.Updates -> UpdatesScreen()
        is Route.Player -> PlayerScreen(route.item)
    }
}

/** A row for headers in the drawer etc. */
@Composable
fun LabelRow(text: String, modifier: Modifier = Modifier) {
    Row(modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(text, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** Space for system bars on pages without a Scaffold. */
val Modifier.systemBars: Modifier get() = this.statusBarsPadding().navigationBarsPadding()


/** 4.6.0: after a long time playing without a touch: carry on, or it pauses in a minute (My Settings -> Player). */
@Composable
private fun StillThereDialog(app: NexusApp) {
    var left by remember { mutableStateOf(60) }
    LaunchedEffect(Unit) {
        while (left > 0) { kotlinx.coroutines.delay(1000); left-- }
        app.playback.stillThere(false)
    }
    androidx.compose.material3.AlertDialog(onDismissRequest = {}, title = { Text("Are you still there?") },
        text = { Text("The video pauses in $left s unless you carry on.") },
        confirmButton = { androidx.compose.material3.TextButton(onClick = { app.playback.stillThere(true) }) { Text("Keep playing") } },
        dismissButton = { androidx.compose.material3.TextButton(onClick = { app.playback.stillThere(false) }) { Text("Pause") } })
}
