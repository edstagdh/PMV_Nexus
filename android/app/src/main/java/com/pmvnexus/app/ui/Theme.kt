package com.pmvnexus.app.ui

import android.app.UiModeManager
import android.content.Context
import android.content.res.Configuration
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val Orange = Color(0xFFF97316)

private val Colors = darkColorScheme(
    primary = Orange,
    onPrimary = Color.White,
    secondary = Color(0xFFFB923C),
    background = Color(0xFF0E0E11),
    onBackground = Color(0xFFEDEDEF),
    surface = Color(0xFF17171C),
    onSurface = Color(0xFFEDEDEF),
    surfaceVariant = Color(0xFF232329),
    onSurfaceVariant = Color(0xFFA1A1AA),
    error = Color(0xFFF87171),
)

@Composable
fun NexusTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = Colors, content = content)
}

/** Android TV (remote control, no touch): bigger cards, no swipe gestures in the player. */
fun isTv(context: Context): Boolean {
    val ui = context.getSystemService(Context.UI_MODE_SERVICE) as UiModeManager
    return ui.currentModeType == Configuration.UI_MODE_TYPE_TELEVISION
}
