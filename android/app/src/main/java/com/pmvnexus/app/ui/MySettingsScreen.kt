package com.pmvnexus.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.DevicePrefs
import com.pmvnexus.app.Lock
import com.pmvnexus.app.MainActivity
import com.pmvnexus.app.copy
import com.pmvnexus.app.jo
import com.pmvnexus.app.obj
import com.pmvnexus.app.str
import kotlinx.coroutines.launch

/**
 * My Settings: this device's look, layout and player (kept on the device: a phone and a TV want
 * different things), the account's generic ones (shared with the web pages), the app lock.
 */
@Composable
fun MySettingsScreen(onSignedOut: () -> Unit) {
    val app = LocalApp.current
    val context = LocalContext.current
    val entry = LocalEntry.current
    val scope = rememberCoroutineScope()
    val prefs = app.ui
    val shared = app.shared
    var tab by keepState("tab") { "look" }
    var pinDialog by remember { mutableStateOf(false) }
    var pwDialog by remember { mutableStateOf(false) }
    var barDialog by remember { mutableStateOf(false) }
    var menuDialog by remember { mutableStateOf(false) }
    var cardDialog by remember { mutableStateOf(false) }
    var chipKind by remember { mutableStateOf("") }
    var resetAsk by remember { mutableStateOf(false) }
    val tabs = listOf("look" to "Look", "layout" to "Layout", "player" to "Player", "account" to "Account", "lock" to "App lock")
    fun share(key: String, value: Any?) = scope.launch { shared.set(key, value) }
    Screen(title = "My Settings") { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                tabs.forEach { (k, label) -> Chip(label, color = MaterialTheme.colorScheme.primary, selected = tab == k) { tab = k } }
            }
            Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 96.dp)) {
                when (tab) {
                    "look" -> {
                        SectionTitle("This device")
                        ChoiceRow("Theme", prefs.theme, listOf("dark" to "Dark", "amoled" to "Black (AMOLED)", "light" to "Light", "system" to "As the system")) { prefs.theme = it }
                        Text("Accent colour", style = MaterialTheme.typography.bodyLarge, modifier = Modifier.padding(top = 8.dp))
                        Row(Modifier.horizontalScroll(rememberScrollState()).padding(vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            DevicePrefs.ACCENTS.forEach { hex ->
                                Box(Modifier.size(34.dp).clip(CircleShape).background(parseColor(hex))
                                    .border(if (prefs.accent.equals(hex, true)) 3.dp else 0.dp, MaterialTheme.colorScheme.onSurface, CircleShape)
                                    .clickable { prefs.accent = hex })
                            }
                        }
                        TextRow("Your own accent (#RRGGBB)", prefs.accent) { v -> if (DevicePrefs.HEX.matches(v.trim())) prefs.accent = v.trim() else context.toast("Use #RRGGBB, e.g. #F97316") }
                        SliderRow("Text size", prefs.textScale.toFloat(), 80f..140f, steps = 11, format = { "${it.toInt()} %" }) { prefs.textScale = it.toInt() }
                        SliderRow("Rounded corners", prefs.roundCorners.toFloat(), 0f..24f, steps = 11, format = { "${it.toInt()} dp" }) { prefs.roundCorners = it.toInt() }
                        SectionTitle("Videos")
                        ChoiceRow("Library view", prefs.libraryView, listOf("grid" to "Grid", "list" to "List")) { prefs.libraryView = it }
                        ChoiceRow("Columns", prefs.columns.toString(), listOf("0" to "Automatic (by card size)") + (1..8).map { "$it" to "$it" }) { prefs.columns = it.toInt() }
                        ChoiceRow("Card size", prefs.cardSize, listOf("s" to "Small", "m" to "Medium", "l" to "Large"), hint = "With automatic columns.") { prefs.cardSize = it }
                        ChoiceLikeRow("What cards show", prefs.cardShows.joinToString(", ")) { cardDialog = true }
                        ChoiceRow("Performer pictures", prefs.performerGrid, listOf("s" to "Small", "m" to "Medium", "l" to "Large")) { prefs.performerGrid = it }
                        SectionTitle("Shared with the web pages (your account)")
                        SwitchRow("How far I watched, on thumbnails", shared.watchedBar) { share("watchedBar", it) }
                        SwitchRow("Coloured badges", shared.chipColorsOn, hint = "Performers by gender, tags, music, creators.") { share("chipColorsOn", it) }
                        if (shared.chipColorsOn) Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            listOf("female" to "Female", "male" to "Male", "trans" to "Trans", "unknown" to "Unknown", "tag" to "Tags", "music" to "Music", "creator" to "Creators").forEach { (k, label) ->
                                Chip(label, color = parseColor(shared.chipColor(k))) { chipKind = k }
                            }
                        }
                        ChoiceRow("Radar colours", shared.ui.str("radarTheme", "teal"), listOf("teal" to "Teal", "violet" to "Violet", "lime" to "Lime", "ocean" to "Ocean")) { share("radarTheme", it) }
                    }
                    "layout" -> {
                        SectionTitle("This device")
                        SwitchRow("Bottom bar", prefs.bottomBar, hint = "Not on a TV.") { prefs.bottomBar = it }
                        ChoiceLikeRow("In the bottom bar", prefs.barItems.mapNotNull { Places.byKey(it)?.label }.joinToString(", ")) { barDialog = true }
                        ChoiceLikeRow("The menu: order and what shows", "${Places.menu(app.session, prefs.menuOrder, prefs.menuHidden).size} places") { menuDialog = true }
                        ChoiceRow("Start on", prefs.startScreen, Places.all.filter { it.key != "discover" && it.allowed(app.session) }.map { it.key to it.label }) { prefs.startScreen = it }
                        ChoiceRow("Library sort on this device", prefs.librarySort, listOf("" to "As my account's (below)") + LibKeys.SORTS) { prefs.librarySort = it }
                        ChoiceRow("Videos per page", prefs.pageSize.toString(), listOf(30, 60, 90, 120, 200).map { "$it" to "$it" }) { prefs.pageSize = it.toInt() }
                        SectionTitle("Shared with the web pages (your account)")
                        ChoiceRow("Default sort", shared.defaultSort, LibKeys.SORTS.filter { it.first != "random" }) { share("defaultSort", it) }
                        ChoiceRow("Default direction", shared.defaultDir, listOf("desc" to "Highest / newest first", "asc" to "Lowest / oldest first")) { share("defaultDir", it) }
                        SliderRow("Related videos", shared.relatedCount.toFloat(), 0f..40f, steps = 39) { share("relatedCount", it.toInt()) }
                        ChoiceRow("Related videos order", shared.relatedOrder, listOf("best" to "Best matches first", "random" to "Random among them")) { share("relatedOrder", it) }
                        ChoiceRow("Play on the Playlists page", shared.playlistPlay, listOf("order" to "In order", "shuffle" to "Shuffled")) { share("playlistPlay", it) }
                        SectionTitle("Pop-ups for background updates")
                        listOf("download" to "Downloads", "reencode" to "Re-encodes", "upload" to "Uploads", "job" to "Jobs", "duplicate" to "Duplicates", "radar" to "Radar").forEach { (k, label) ->
                            SwitchRow(label, shared.toast(k)) { v -> share("toasts", (shared.ui.obj("toasts")?.copy() ?: jo()).put(k, v)) }
                        }
                    }
                    "player" -> {
                        // 4.6.0: in groups, autoplay first
                        SectionTitle("Playing (this device)")
                        SwitchRow("Autoplay", prefs.autoplayNext, hint = "Plays the next video by itself when one ends: in a playlist, or the related videos.") { prefs.autoplayNext = it }
                        SwitchRow("Loop a video", prefs.loop, hint = "The player's loop button changes it for the video playing.") { prefs.loop = it }
                        SwitchRow("Start muted", prefs.startMuted) { prefs.startMuted = it }
                        ChoiceRow("Speed", prefs.speed.toString(), listOf("0.5", "0.75", "1.0", "1.25", "1.5", "2.0").map { it to "${it}×" }) { prefs.speed = it.toFloat() }
                        ChoiceRow("Quality", prefs.quality, listOf("original" to "The original file", "720" to "Converted while watching (smaller)"),
                            hint = "Converting needs the server's \"converting while watching\" switched on.") { prefs.quality = it }
                        SectionTitle("Touch")
                        SwitchRow("Swipe the player down for the mini-player", prefs.swipeToMini, hint = "On a video's page; swipe up for full screen.") { prefs.swipeToMini = it }
                        SwitchRow("Swipe for brightness and volume", prefs.gestures, hint = "Full screen, touch screens; not on a TV.") { prefs.gestures = it }
                        ChoiceRow("Brightness on the", prefs.brightnessSide, listOf("left" to "Left half (volume right)", "right" to "Right half (volume left)")) { prefs.brightnessSide = it }
                        ChoiceRow("Double tap left / right skips", prefs.doubleTapSeek.toString(), listOf("0" to "Off", "5" to "5 s", "10" to "10 s", "15" to "15 s", "30" to "30 s")) { prefs.doubleTapSeek = it.toInt() }
                        ChoiceRow("Skip buttons", prefs.seekStep.toString(), listOf("5", "10", "15", "30", "60").map { it to "$it s" }) { prefs.seekStep = it.toInt() }
                        SectionTitle("Screen and phone")
                        SwitchRow("Keep the screen on while a video plays", prefs.keepScreenOn, hint = "Also in the mini-player.") { prefs.keepScreenOn = it }
                        ChoiceRow("Ask \"Are you still there?\"", prefs.stillThereMinutes.toString(),
                            listOf("0" to "Never", "30" to "After 30 minutes", "60" to "After 1 hour", "90" to "After 1½ hours", "120" to "After 2 hours", "180" to "After 3 hours"),
                            hint = "After that long playing without a touch; no answer within a minute pauses the video.") { prefs.stillThereMinutes = it.toInt() }
                        SwitchRow("Pause when the phone is turned face down", prefs.faceDownPause, hint = "Like silencing a call; only while a video plays.") { prefs.faceDownPause = it }
                        ChoiceRow("Full screen turns", prefs.orientation, listOf("video" to "To suit the video", "landscape" to "Always landscape", "sensor" to "With the phone", "keep" to "Not at all")) { prefs.orientation = it }
                        SwitchRow("Keep playing in a small window", prefs.pip, hint = "When you leave the app during a full-screen video.") { prefs.pip = it }
                        SliderRow("Controls hide after", prefs.controllerTimeout.toFloat(), 1f..15f, steps = 13, format = { "${it.toInt()} s" }) { prefs.controllerTimeout = it.toInt() }
                        SectionTitle("Mosaic")
                        ChoiceRow("A tap on a poster", prefs.mosaicTap, listOf("preview" to "Plays its preview (a second tap opens it)", "open" to "Opens it")) { prefs.mosaicTap = it }
                        SwitchRow("Previews with sound", prefs.mosaicSound) { prefs.mosaicSound = it }
                        SectionTitle("Shared with the web pages (your account)")
                        SwitchRow("Continue where I left off", shared.resumePlayback) { share("resumePlayback", it) }
                    }
                    "account" -> {
                        SectionTitle("Account")
                        InfoRow("Signed in as", app.session.username)
                        InfoRow("Role", app.session.role)
                        InfoRow("Server", app.prefs.server)
                        InfoRow("This app", appVersion(context))
                        InfoRow("Server version", app.live.serverVersion)
                        if (app.session.can("self.password_reset")) GhostButton("Change my password", icon = Ic.Key) { pwDialog = true }
                        var askSignOut by remember { mutableStateOf(false) }
                        GhostButton("Sign out", icon = Ic.Logout, modifier = Modifier.padding(top = 8.dp)) { askSignOut = true }
                        if (askSignOut) SignOutDialog(onDismiss = { askSignOut = false }, onSignedOut = onSignedOut)
                        SectionTitle("This device")
                        InfoRow("Downloaded videos", "${app.downloads.items.size}")
                        GhostButton("Reset this device's settings", icon = Ic.Refresh) { resetAsk = true }
                    }
                    "lock" -> {
                        val activity = context as? MainActivity
                        SectionTitle("App lock")
                        Hint(if (app.prefs.hasPin) "The app opens with your PIN." else "No PIN: anyone with this device can open the app.")
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            GhostButton(if (app.prefs.hasPin) "Change PIN" else "Set a PIN", icon = Ic.Lock) { pinDialog = true }
                            if (app.prefs.hasPin) GhostButton("Remove PIN", danger = true) { Lock.removePin(app.prefs); tab = "lock"; prefs.reset0() }
                        }
                        if (app.prefs.hasPin && activity != null) {
                            val canBio = Lock.biometricAvailable(activity)
                            SwitchRow("Unlock with fingerprint or face", app.prefs.biometric && canBio, enabled = canBio,
                                hint = if (canBio) "" else "This device has no fingerprint or face unlock set up.") { app.prefs.biometric = it; prefs.reset0() }
                            ChoiceRow("Lock again", app.prefs.lockAfterMs.toString(), listOf("0" to "At once", "60000" to "After 1 minute", "300000" to "After 5 minutes", "900000" to "After 15 minutes")) {
                                app.prefs.lockAfterMs = it.toLong(); prefs.reset0()
                            }
                        }
                        SwitchRow("Hide from recent apps and screenshots", app.prefs.secureWindow) { app.prefs.secureWindow = it; activity?.applySecureWindow(); prefs.reset0() }
                    }
                }
            }
        }
    }
    if (pinDialog) PinDialog(onDismiss = { pinDialog = false }) { pin -> Lock.setPin(app.prefs, pin); pinDialog = false; prefs.reset0(); context.toast("PIN saved") }
    if (pwDialog) PasswordDialog(onDismiss = { pwDialog = false })
    if (barDialog) OrderPickDialog("In the bottom bar (up to 5)", (Places.all.filter { it.allowed(app.session) } + Places.more).map { it.key to it.label }, prefs.barItems, max = 5,
        onDismiss = { barDialog = false }) { prefs.barItems = it }
    if (menuDialog) OrderPickDialog("The menu", Places.all.filter { it.allowed(app.session) }.map { it.key to it.label },
        Places.menu(app.session, prefs.menuOrder, prefs.menuHidden).map { it.key }, max = 99, onDismiss = { menuDialog = false }) { shown ->
        prefs.menuOrder = shown + Places.all.map { it.key }.filter { it !in shown }
        prefs.menuHidden = Places.all.map { it.key }.filter { it !in shown }
    }
    if (cardDialog) OrderPickDialog("What cards show", DevicePrefs.CARD_PARTS.map { it to cardLabel(it) }, prefs.cardShows, max = 99, ordered = false,
        onDismiss = { cardDialog = false }) { prefs.cardShows = it }
    if (chipKind.isNotEmpty()) {
        val k = chipKind
        val palette = listOf("#EC4899", "#F472B6", "#38BDF8", "#3B82F6", "#C084FC", "#A855F7", "#94A3B8", "#EAB308", "#F59E0B", "#22C55E", "#10B981", "#F97316", "#EF4444", "#14B8A6")
        AlertDialog(onDismissRequest = { chipKind = "" }, title = { Text("Colour") },
            text = {
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    palette.forEach { hex ->
                        Box(Modifier.size(34.dp).clip(CircleShape).background(parseColor(hex)).clickable {
                            share("chipColors", (shared.ui.obj("chipColors")?.copy() ?: jo()).put(k, hex)); chipKind = ""
                        })
                    }
                }
            },
            confirmButton = { TextButton(onClick = { chipKind = "" }) { Text("Close") } })
    }
    if (resetAsk) ConfirmDialog("Reset this device's settings?", "Look, layout and player go back to how they started. Your account's settings stay.", confirm = "Reset",
        onDismiss = { resetAsk = false }) { prefs.reset() }
}

private fun cardLabel(k: String) = mapOf("creator" to "Creator", "performers" to "Performers", "duration" to "Length", "quality" to "Quality", "watched" to "How far I watched",
    "rating" to "Rating", "views" to "Views", "added" to "When added", "size" to "File size", "codec" to "Codec")[k] ?: k

/** Redraws the settings after a change kept outside DevicePrefs (the app lock). */
private fun DevicePrefs.reset0() { val v = textScale; textScale = v }

/** Pick and order (or just pick) items. */
@Composable
fun OrderPickDialog(title: String, options: List<Pair<String, String>>, selected: List<String>, max: Int, ordered: Boolean = true,
                    onDismiss: () -> Unit, onDone: (List<String>) -> Unit) {
    val chosen = remember { mutableStateListOf<String>().also { l -> l.addAll(selected.filter { s -> options.any { it.first == s } }) } }
    val context = LocalContext.current
    AlertDialog(onDismissRequest = onDismiss, title = { Text(title) },
        text = {
            LazyColumn {
                val list = chosen.mapNotNull { k -> options.firstOrNull { it.first == k } } + options.filter { it.first !in chosen }
                items(list.size) { i ->
                    val (k, label) = list[i]
                    val on = k in chosen
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                        Checkbox(checked = on, onCheckedChange = { v ->
                            if (v) { if (chosen.size >= max) context.toast("At most $max") else chosen.add(k) } else chosen.remove(k)
                        })
                        Text(label, modifier = Modifier.weight(1f))
                        if (ordered && on) {
                            val idx = chosen.indexOf(k)
                            IconButton(enabled = idx > 0, onClick = { chosen.add(idx - 1, chosen.removeAt(idx)) }) { Icon(Ic.ArrowUp, "Up") }
                            IconButton(enabled = idx < chosen.lastIndex, onClick = { chosen.add(idx + 1, chosen.removeAt(idx)) }) { Icon(Ic.ArrowDown, "Down") }
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { onDone(chosen.toList()); onDismiss() }) { Text("Save") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}

@Composable
fun PinDialog(onDismiss: () -> Unit, onSave: (String) -> Unit) {
    var pin by remember { mutableStateOf("") }
    var again by remember { mutableStateOf("") }
    val ok = pin.length >= 4 && pin == again
    AlertDialog(onDismissRequest = onDismiss, title = { Text("PIN for PMV Nexus") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(pin, { v -> pin = v.filter { it.isDigit() }.take(12) }, label = { Text("PIN (4–12 digits)") }, singleLine = true,
                    visualTransformation = PasswordVisualTransformation(), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
                OutlinedTextField(again, { v -> again = v.filter { it.isDigit() }.take(12) }, label = { Text("The same PIN again") }, singleLine = true,
                    visualTransformation = PasswordVisualTransformation(), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                    isError = again.isNotEmpty() && again != pin)
            }
        },
        confirmButton = { TextButton(onClick = { onSave(pin) }, enabled = ok) { Text("Save") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}

@Composable
private fun PasswordDialog(onDismiss: () -> Unit) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var current by remember { mutableStateOf("") }
    var next by remember { mutableStateOf("") }
    var again by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Change my password") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Field(current, { current = it }, "Current password", secret = true)
                Field(next, { next = it }, "New password", secret = true)
                Field(again, { again = it }, "New password again", secret = true)
                if (again.isNotEmpty() && again != next) Text("The new passwords differ", color = MaterialTheme.colorScheme.error)
            }
        },
        confirmButton = {
            TextButton(enabled = current.isNotEmpty() && next.isNotEmpty() && next == again, onClick = {
                entry.task(context, "Password changed") {
                    app.api.post("/api/me/password", jo("current_password" to current, "new_password" to next))
                    onDismiss()
                }
            }) { Text("Change") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
}


/** 4.6.0: signing out keeps the downloads (they play signed out too) unless you tick to delete them. */
@Composable
fun SignOutDialog(onDismiss: () -> Unit, onSignedOut: () -> Unit) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val n = app.downloads.items.size
    var wipe by remember { mutableStateOf(false) }
    androidx.compose.material3.AlertDialog(onDismissRequest = onDismiss, title = { Text("Sign out?") },
        text = {
            Column {
                Text(if (n == 0) "You can sign in again with your account." else "Your $n downloaded videos stay on this device and still play without signing in, unless you delete them.",
                    style = MaterialTheme.typography.bodyMedium)
                if (n > 0) SwitchRow("Also delete the $n downloads", wipe) { wipe = it }
            }
        },
        confirmButton = { androidx.compose.material3.TextButton(onClick = {
            onDismiss()
            entry.task(context) {
                if (wipe) { app.playback.stop(); app.downloads.removeAll(); app.ui.offlineOrder = emptyList() }
                app.api.signOut(); onSignedOut()
            }
        }) { Text("Sign out") } },
        dismissButton = { androidx.compose.material3.TextButton(onClick = onDismiss) { Text("Cancel") } })
}
