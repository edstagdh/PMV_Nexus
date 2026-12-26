package com.pmvnexus.app.ui

import android.os.SystemClock
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.Lock
import com.pmvnexus.app.MainActivity
import com.pmvnexus.app.NexusApp

/** The app lock: the PIN, or the fingerprint / face when switched on. Five wrong PINs: wait 30 seconds. */
@Composable
fun LockScreen(app: NexusApp, activity: MainActivity, onUnlocked: () -> Unit) {
    var pin by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    var wrong by remember { mutableIntStateOf(0) }
    var waitUntil by remember { mutableLongStateOf(0L) }
    val canBio = app.prefs.biometric && Lock.biometricAvailable(activity)

    fun bio() = Lock.promptBiometric(activity, "Unlock PMV Nexus", "Use the PIN") { onUnlocked() }
    LaunchedEffect(Unit) { if (canBio) bio() }

    fun tryPin() {
        val now = SystemClock.elapsedRealtime()
        if (now < waitUntil) {
            error = "Too many tries — wait ${(waitUntil - now) / 1000 + 1} s"
            return
        }
        if (Lock.check(app.prefs, pin)) {
            onUnlocked()
        } else {
            wrong++
            pin = ""
            if (wrong >= 5) {
                wrong = 0
                waitUntil = now + 30_000
                error = "Too many tries — wait 30 s"
            } else {
                error = "Wrong PIN"
            }
        }
    }

    Column(
        Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Icon(Icons.Filled.Lock, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
        Spacer(Modifier.height(12.dp))
        Text("PMV Nexus is locked", style = MaterialTheme.typography.titleLarge)
        Spacer(Modifier.height(20.dp))
        OutlinedTextField(
            value = pin,
            onValueChange = { v -> pin = v.filter { it.isDigit() }.take(12); error = "" },
            label = { Text("PIN") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { tryPin() }),
            isError = error.isNotEmpty(),
            supportingText = { if (error.isNotEmpty()) Text(error) },
            modifier = Modifier.widthIn(max = 320.dp),
        )
        Spacer(Modifier.height(12.dp))
        Button(onClick = { tryPin() }, enabled = pin.length >= 4) { Text("Unlock") }
        if (canBio) {
            Spacer(Modifier.height(8.dp))
            OutlinedButton(onClick = { bio() }) { Text("Use fingerprint or face") }
        }
    }
}
