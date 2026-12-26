package com.pmvnexus.app.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.AppRelease
import com.pmvnexus.app.Updater
import kotlinx.coroutines.launch

/**
 * 4.5.0: App updates -- the version on this device, the server's and the newest release; check, download
 * (with its SHA-256 checked) and install through Android's installer; when and what to look for.
 */
@Composable
fun UpdatesScreen() {
    val app = LocalApp.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val up = app.updater
    val prefs = app.ui
    var notesOf by remember { mutableStateOf<AppRelease?>(null) }
    var askSignature by remember { mutableStateOf(false) }
    var askAllow by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { if (up.releases.isEmpty() && !up.checking) up.check() }

    fun install() {
        val file = up.ready ?: return
        if (!up.mayInstall()) { askAllow = true; return }
        if (up.sameSignature(file) == false) { askSignature = true; return }
        scope.launch { runCatching { up.install(context) }.onFailure { context.toast(errorText(it), long = true) } }
    }

    Screen(title = "App updates", actions = {
        androidx.compose.material3.IconButton(onClick = { scope.launch { up.check() } }, enabled = !up.checking) { androidx.compose.material3.Icon(Ic.Refresh, "Check now") }
    }) { pad ->
        Column(Modifier.padding(pad).verticalScroll(rememberScrollState()).padding(horizontal = 12.dp).padding(bottom = 96.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            val target = up.target()
            val offer = up.available()
            Panel("Versions") {
                Column {
                    InfoRow("On this device", up.installed)
                    InfoRow("Your server", app.live.serverVersion ?: "—")
                    InfoRow("App on your server", up.onServer?.version ?: if (up.checking) "Looking…" else "—")
                    InfoRow("Newest release", up.releases.firstOrNull()?.version ?: up.serverKnowsLatest.ifEmpty { if (up.checking) "Looking…" else "—" }
                        + if (up.releases.isEmpty() && up.serverKnowsLatest.isNotEmpty()) " (as your server knows)" else "")
                    if (prefs.lastUpdateCheck > 0) Hint("Checked " + Fmt.ago(prefs.lastUpdateCheck / 1000.0))
                    app.live.serverVersion?.let { sv ->
                        val d = Updater.compare(up.installed, sv)
                        if (d != 0) Hint(if (d < 0) "This app is older than your server ($sv): some pages may miss newer features." else "This app is newer than your server ($sv): update the server too, or pick “The server's version” below.")
                    }
                }
            }
            if (up.checking) LinearProgressIndicator(Modifier.fillMaxWidth())
            if (up.lastError.isNotEmpty()) ErrorBox("Couldn't check: ${up.lastError}", { scope.launch { up.check() } })
            if (up.status.isNotEmpty()) Pill(up.status, MaterialTheme.colorScheme.tertiary)

            when {
                up.ready != null -> Panel("Version ${up.readyVersion} is downloaded", subtitle = "Checked against the release's SHA-256.") {
                    Column {
                        Hint("Android asks you to confirm the update. Your settings, sign-in and downloaded videos stay.")
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            PrimaryButton("Install") { install() }
                            GhostButton("Delete the download") { up.forget() }
                        }
                    }
                }
                offer != null -> Panel("Version ${offer.version} is available", subtitle = listOfNotNull(if (offer.fromServer) "from your server" else "from GitHub", offer.publishedAt.take(10).ifEmpty { null },
                    if (offer.apkSize > 0) Fmt.bytes(offer.apkSize.toDouble()) else null).joinToString(" · ")) {
                    Column {
                        if (Updater.compare(offer.version, up.installed) < 0) Hint("This is older than the app you have: it matches your server's version.")
                        if (up.downloading) {
                            LinearProgressIndicator(progress = { up.progress }, modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp))
                            Hint("Downloading… ${(up.progress * 100).toInt()} %")
                        } else Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            PrimaryButton("Download") { scope.launch { runCatching { up.download(offer) } } }
                            if (!offer.fromServer || up.releases.any { it.version == offer.version }) GhostButton("What's new") { notesOf = up.releases.firstOrNull { it.version == offer.version } ?: offer }
                            if (prefs.skippedVersion != offer.version) GhostButton("Skip it") { prefs.skippedVersion = offer.version }
                        }
                        if (prefs.skippedVersion == offer.version) Hint("Skipped: you won't be told about this version again (a newer one will show).")
                    }
                }
                target != null -> Panel("You have the version to have", subtitle = if (prefs.updateTarget == "server") "Your server's version." else "The newest release.") {
                    TextButton(onClick = { notesOf = target }) { Text("What's new in ${target.version}") }
                }
                up.releases.isNotEmpty() && prefs.updateTarget == "server" -> Hint("No release of your server's version (${app.live.serverVersion}) has an Android app.")
                !up.checking && up.lastError.isEmpty() && prefs.lastUpdateCheck > 0 && up.releases.isEmpty() ->
                    Hint("No published release has the Android app yet: it's attached to releases from the first version tagged with it on.")
            }

            Panel("When and what") {
                Column {
                    ChoiceRow("Look for updates", prefs.updateCheck, listOf("open" to "Each time the app opens", "daily" to "Once a day", "weekly" to "Once a week", "never" to "Only when I check")) { prefs.updateCheck = it }
                    ChoiceRow("Get updates from", prefs.updateSource, listOf("both" to "My server, else GitHub", "server" to "Only my server (no internet)", "github" to "Only GitHub")) { prefs.updateSource = it }
                    ChoiceRow("Which version", prefs.updateTarget, listOf("newest" to "The newest release", "server" to "The server's version")) { prefs.updateTarget = it }
                    SwitchRow("Download by itself", prefs.autoDownload, hint = "When an update is found, it downloads in the background; installing still asks you.") { prefs.autoDownload = it }
                    Hint("Your server keeps the app of its own version (Setup.exe brings it; otherwise the server gets it from GitHub), so phones without internet can update from it. GitHub: the project's published releases (${Updater.REPO}). An update installs over this app only when both are signed with the same key.")
                    TextButton(onClick = { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(Updater.RELEASES_PAGE))) }) { Text("All releases on GitHub") }
                }
            }

            if (up.releases.size > 1) Panel("Earlier releases") {
                Column {
                    up.releases.take(10).forEach { r ->
                        Row(Modifier.fillMaxWidth()) {
                            Column(Modifier.weight(1f).padding(vertical = 4.dp)) {
                                Text(r.version + if (r.version == up.installed) " · this one" else "", style = MaterialTheme.typography.bodyMedium)
                                Hint(r.publishedAt.take(10))
                            }
                            TextButton(onClick = { notesOf = r }) { Text("Notes") }
                            if (r.version != up.installed && !up.downloading) TextButton(onClick = { scope.launch { runCatching { up.download(r) } } }) { Text("Get") }
                        }
                    }
                }
            }
        }
    }
    notesOf?.let { r ->
        androidx.compose.material3.AlertDialog(onDismissRequest = { notesOf = null }, title = { Text(r.name) },
            text = { Column(Modifier.verticalScroll(rememberScrollState())) { parseMarkdown(r.notes.ifBlank { "No notes." }).forEach { MdView(it) } } },
            confirmButton = { TextButton(onClick = { notesOf = null }) { Text("Close") } },
            dismissButton = { TextButton(onClick = { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(r.page))) }) { Text("On GitHub") } })
    }
    if (askAllow) ConfirmDialog("Allow installing updates?", "Android needs your permission once: turn on “Allow from this source” for PMV Nexus, then come back and tap Install.",
        confirm = "Open the setting", onDismiss = { askAllow = false }) { up.openInstallSetting(context) }
    if (askSignature) ConfirmDialog("Signed with another key",
        "This APK isn't signed with the same key as the app you have (one of them is a test build), so Android won't install it over this one. Remove PMV Nexus first (its downloaded videos and settings go with it), then install it from the release page.",
        confirm = "Open the release page", onDismiss = { askSignature = false }) {
        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(up.releases.firstOrNull { it.version == up.readyVersion }?.page ?: Updater.RELEASES_PAGE)))
    }
}
