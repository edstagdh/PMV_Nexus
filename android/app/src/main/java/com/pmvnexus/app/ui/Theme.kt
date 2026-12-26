package com.pmvnexus.app.ui

import android.app.UiModeManager
import android.content.Context
import android.content.res.Configuration
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.DevicePrefs

/** The app's colours: the theme and accent you picked (My Settings -> Look). */
fun parseColor(hex: String, fallback: Color = Color(0xFFF97316)): Color =
    runCatching { Color(android.graphics.Color.parseColor(hex)) }.getOrDefault(fallback)

/** Dark text on light accents, white on the rest. */
fun onColor(c: Color): Color = if (0.299 * c.red + 0.587 * c.green + 0.114 * c.blue > 0.62) Color(0xFF111114) else Color.White

val LocalDevicePrefs = staticCompositionLocalOf<DevicePrefs> { error("no prefs") }

@Composable
fun NexusTheme(prefs: DevicePrefs, content: @Composable () -> Unit) {
    val accent = parseColor(prefs.accent)
    val mode = prefs.theme
    val dark = when (mode) { "light" -> false; "system" -> isSystemInDarkTheme(); else -> true }
    val amoled = mode == "amoled"
    val scheme = if (dark) {
        val bg = if (amoled) Color.Black else Color(0xFF0E0E11)
        val surface = if (amoled) Color(0xFF0A0A0C) else Color(0xFF17171C)
        darkColorScheme(
            primary = accent, onPrimary = onColor(accent),
            primaryContainer = lerp(surface, accent, 0.28f), onPrimaryContainer = Color.White,
            secondary = lerp(accent, Color.White, 0.25f), onSecondary = onColor(accent),
            secondaryContainer = lerp(surface, accent, 0.18f), onSecondaryContainer = Color.White,
            tertiary = Color(0xFF38BDF8),
            background = bg, onBackground = Color(0xFFEDEDEF),
            surface = surface, onSurface = Color(0xFFEDEDEF),
            surfaceVariant = if (amoled) Color(0xFF16161A) else Color(0xFF232329), onSurfaceVariant = Color(0xFFA1A1AA),
            surfaceContainer = if (amoled) Color(0xFF0D0D10) else Color(0xFF1B1B21),
            surfaceContainerHigh = if (amoled) Color(0xFF131317) else Color(0xFF212128),
            surfaceContainerHighest = if (amoled) Color(0xFF19191E) else Color(0xFF28282F),
            surfaceContainerLow = if (amoled) Color(0xFF060607) else Color(0xFF141418),
            outline = Color(0xFF3F3F46), outlineVariant = Color(0xFF2A2A31),
            error = Color(0xFFF87171), onError = Color(0xFF111114),
        )
    } else {
        lightColorScheme(
            primary = accent, onPrimary = onColor(accent),
            primaryContainer = lerp(Color.White, accent, 0.18f), onPrimaryContainer = Color(0xFF111114),
            secondary = lerp(accent, Color.Black, 0.2f), onSecondary = Color.White,
            secondaryContainer = lerp(Color.White, accent, 0.12f), onSecondaryContainer = Color(0xFF111114),
            tertiary = Color(0xFF0284C7),
            background = Color(0xFFF7F7F8), onBackground = Color(0xFF18181B),
            surface = Color.White, onSurface = Color(0xFF18181B),
            surfaceVariant = Color(0xFFEDEDF0), onSurfaceVariant = Color(0xFF52525B),
            surfaceContainer = Color(0xFFF1F1F4), surfaceContainerHigh = Color(0xFFEBEBEF),
            surfaceContainerHighest = Color(0xFFE4E4E9), surfaceContainerLow = Color(0xFFF7F7F9),
            outline = Color(0xFFD4D4D8), outlineVariant = Color(0xFFE4E4E7),
            error = Color(0xFFDC2626), onError = Color.White,
        )
    }
    val r = prefs.roundCorners
    val shapes = Shapes(
        extraSmall = RoundedCornerShape((r / 3).dp), small = RoundedCornerShape((r / 2).dp),
        medium = RoundedCornerShape(r.dp), large = RoundedCornerShape((r * 4 / 3).dp), extraLarge = RoundedCornerShape((r * 2).dp),
    )
    val density = LocalDensity.current
    val scaled = Density(density.density, density.fontScale * prefs.textScale / 100f)
    CompositionLocalProvider(LocalDensity provides scaled, LocalDevicePrefs provides prefs) {
        MaterialTheme(colorScheme = scheme, shapes = shapes, typography = Typography(), content = content)
    }
}

/** Android TV (remote control, no touch): bigger cards, no swipe gestures in the player, no bottom bar. */
fun isTv(context: Context): Boolean {
    val ui = context.getSystemService(Context.UI_MODE_SERVICE) as UiModeManager
    return ui.currentModeType == Configuration.UI_MODE_TYPE_TELEVISION
}
