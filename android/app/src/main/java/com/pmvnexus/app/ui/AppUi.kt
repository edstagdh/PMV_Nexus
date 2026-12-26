package com.pmvnexus.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import com.pmvnexus.app.MainActivity
import com.pmvnexus.app.NexusApp

/** What the player plays: a video on the server (streamed) or one saved on this device. */
data class PlayItem(val id: String, val title: String, val uri: String, val online: Boolean, val startMs: Long)

sealed interface Screen {
    data object Library : Screen
    data object Settings : Screen
    data class Player(val item: PlayItem) : Screen
}

@Composable
fun AppUi(app: NexusApp, activity: MainActivity) {
    val locked by activity.locked
    var screen by remember { mutableStateOf<Screen>(Screen.Library) }
    // bumped when the session changes (signed in / out): read here every time, so the screens follow it
    var session by remember { mutableIntStateOf(0) }
    var askSignIn by remember { mutableStateOf(false) }
    val current = session
    val offlineOnly = !app.prefs.signedIn && app.downloads.items.isNotEmpty()
    val needSignIn = askSignIn || app.prefs.server.isEmpty() || (!app.prefs.signedIn && app.downloads.items.isEmpty())

    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        when {
            locked -> LockScreen(app, activity) { activity.locked.value = false }
            needSignIn -> SignInScreen(
                app = app,
                onCancel = if (offlineOnly || app.prefs.signedIn) ({ askSignIn = false }) else null,
                onSignedIn = { askSignIn = false; session++; screen = Screen.Library },
            )
            else -> when (val s = screen) {
                Screen.Library -> LibraryScreen(
                    app = app,
                    session = current,
                    onPlay = { screen = Screen.Player(it) },
                    onSettings = { screen = Screen.Settings },
                    onSignIn = { askSignIn = true },
                )
                Screen.Settings -> {
                    BackHandler { screen = Screen.Library }
                    SettingsScreen(app, activity, onBack = { screen = Screen.Library }, onSignedOut = { session++; screen = Screen.Library })
                }
                is Screen.Player -> {
                    BackHandler { screen = Screen.Library }
                    PlayerScreen(app, activity, s.item, onBack = { screen = Screen.Library })
                }
            }
        }
    }
}
