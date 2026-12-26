package com.pmvnexus.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.Api
import com.pmvnexus.app.NexusApp
import kotlinx.coroutines.launch

/** Your PMV Nexus server and account (the same as in the browser). */
@Composable
fun SignInScreen(app: NexusApp, onCancel: (() -> Unit)?, onSignedIn: () -> Unit) {
    var server by remember { mutableStateOf(app.prefs.server) }
    var user by remember { mutableStateOf(app.prefs.username) }
    var password by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    if (onCancel != null) BackHandler { onCancel() }

    fun go() {
        if (busy) return
        busy = true
        error = ""
        scope.launch {
            try {
                app.api.signIn(Api.normalise(server), user.trim(), password)
                password = ""
                onSignedIn()
            } catch (e: Exception) {
                error = e.message ?: "Couldn't reach the server"
            } finally {
                busy = false
            }
        }
    }

    Column(
        Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()).padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Text("PMV Nexus", style = MaterialTheme.typography.headlineMedium, color = MaterialTheme.colorScheme.primary)
        Spacer(Modifier.height(4.dp))
        Text("Sign in to your server", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.height(24.dp))
        val field = Modifier.widthIn(max = 420.dp).fillMaxWidth()
        OutlinedTextField(
            value = server, onValueChange = { server = it; error = "" }, singleLine = true, modifier = field,
            label = { Text("Server address") }, placeholder = { Text("192.168.1.20:8676") },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Next),
            supportingText = { Text("The address you open PMV Nexus at in the browser") },
        )
        OutlinedTextField(
            value = user, onValueChange = { user = it; error = "" }, singleLine = true, modifier = field,
            label = { Text("Username") }, keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
        )
        OutlinedTextField(
            value = password, onValueChange = { password = it; error = "" }, singleLine = true, modifier = field,
            label = { Text("Password") }, visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { go() }),
            isError = error.isNotEmpty(), supportingText = { if (error.isNotEmpty()) Text(error) },
        )
        Spacer(Modifier.height(12.dp))
        Button(onClick = { go() }, enabled = !busy && server.isNotBlank() && user.isNotBlank() && password.isNotEmpty()) {
            Text(if (busy) "Signing in…" else "Sign in")
        }
        if (onCancel != null) {
            TextButton(onClick = onCancel) { Text("Back to my downloads") }
        }
    }
}
