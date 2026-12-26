package com.pmvnexus.app.ui

import android.content.Context
import android.widget.Toast
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.Lock
import com.pmvnexus.app.MainActivity
import com.pmvnexus.app.NexusApp
import kotlinx.coroutines.launch

private val LOCK_AFTER = listOf(0L to "At once", 60_000L to "After 1 minute", 300_000L to "After 5 minutes", 900_000L to "After 15 minutes")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(app: NexusApp, activity: MainActivity, onBack: () -> Unit, onSignedOut: () -> Unit) {
    val context = LocalContext.current
    val prefs = app.prefs
    val scope = rememberCoroutineScope()
    // bumped after a change, so the screen reads the settings again
    var changed by remember { mutableIntStateOf(0) }
    var pinDialog by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf(false) }
    val version = remember { appVersion(context) }

    Scaffold(topBar = {
        TopAppBar(
            title = { Text("Settings") },
            navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back") } },
        )
    }) { inner ->
        changed.let { _ ->
            Column(Modifier.padding(inner).fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Section("Server")
                Text(if (prefs.signedIn) "Signed in to ${prefs.server} as ${prefs.username}" else "Signed out (${prefs.server.ifEmpty { "no server" }})",
                    style = MaterialTheme.typography.bodyMedium)
                if (prefs.signedIn) {
                    OutlinedButton(onClick = {
                        scope.launch {
                            app.api.signOut()
                            changed++
                            onSignedOut()
                        }
                    }) { Text("Sign out") }
                }

                HorizontalDivider()
                Section("App lock")
                Text(if (prefs.hasPin) "The app opens with your PIN." else "No PIN: anyone with this device can open the app.",
                    style = MaterialTheme.typography.bodyMedium)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { pinDialog = true }) { Text(if (prefs.hasPin) "Change PIN" else "Set a PIN") }
                    if (prefs.hasPin) {
                        OutlinedButton(onClick = { Lock.removePin(prefs); changed++ }) { Text("Remove PIN") }
                    }
                }
                if (prefs.hasPin) {
                    val canBio = Lock.biometricAvailable(activity)
                    SwitchRow("Unlock with fingerprint or face", prefs.biometric && canBio, enabled = canBio) {
                        prefs.biometric = it
                        changed++
                    }
                    if (!canBio) Text("This device has no fingerprint or face unlock set up.", style = MaterialTheme.typography.bodySmall)
                    Text("Lock again", style = MaterialTheme.typography.titleSmall)
                    for ((ms, label) in LOCK_AFTER) {
                        Row(
                            Modifier.fillMaxWidth().selectable(selected = prefs.lockAfterMs == ms, role = Role.RadioButton) { prefs.lockAfterMs = ms; changed++ },
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RadioButton(selected = prefs.lockAfterMs == ms, onClick = null)
                            Text(label, modifier = Modifier.padding(start = 8.dp))
                        }
                    }
                }
                SwitchRow("Hide from recent apps and screenshots", prefs.secureWindow) {
                    prefs.secureWindow = it
                    activity.applySecureWindow()
                    changed++
                }

                HorizontalDivider()
                Section("Downloads")
                Text("${app.downloads.items.size} videos on this device. They're kept in the app's own folder, which other apps can't open.",
                    style = MaterialTheme.typography.bodyMedium)
                if (app.downloads.items.isNotEmpty()) {
                    OutlinedButton(onClick = { confirmDelete = true }) { Text("Delete all downloads") }
                }

                HorizontalDivider()
                Section("About")
                Text("PMV Nexus for Android $version", style = MaterialTheme.typography.bodyMedium)
            }
        }
    }

    if (pinDialog) {
        PinDialog(onDismiss = { pinDialog = false }) { pin ->
            Lock.setPin(prefs, pin)
            pinDialog = false
            changed++
            Toast.makeText(context, "PIN saved", Toast.LENGTH_SHORT).show()
        }
    }
    if (confirmDelete) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text("Delete all downloads?") },
            text = { Text("The videos stay on the server; only the copies on this device go.") },
            confirmButton = { TextButton(onClick = { app.downloads.removeAll(); confirmDelete = false; changed++ }) { Text("Delete") } },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Cancel") } },
        )
    }
}

/** The app's version (from the build: the server's VERSION file). */
@Suppress("DEPRECATION")
private fun appVersion(context: Context): String =
    runCatching { context.packageManager.getPackageInfo(context.packageName, 0).versionName }.getOrNull() ?: ""

@Composable
private fun Section(title: String) {
    Text(title, style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.primary)
}

@Composable
private fun SwitchRow(label: String, checked: Boolean, enabled: Boolean = true, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable(enabled = enabled) { onChange(!checked) }.padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(label, modifier = Modifier.weight(1f))
        Switch(checked = checked, onCheckedChange = if (enabled) onChange else null, enabled = enabled)
    }
}

@Composable
private fun PinDialog(onDismiss: () -> Unit, onSave: (String) -> Unit) {
    var pin by remember { mutableStateOf("") }
    var again by remember { mutableStateOf("") }
    val ok = pin.length >= 4 && pin == again
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("PIN for PMV Nexus") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(value = pin, onValueChange = { v -> pin = v.filter { it.isDigit() }.take(12) }, label = { Text("PIN (4–12 digits)") },
                    singleLine = true, visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
                OutlinedTextField(value = again, onValueChange = { v -> again = v.filter { it.isDigit() }.take(12) }, label = { Text("The same PIN again") },
                    singleLine = true, visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                    isError = again.isNotEmpty() && again != pin)
            }
        },
        confirmButton = { TextButton(onClick = { onSave(pin) }, enabled = ok) { Text("Save") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}
