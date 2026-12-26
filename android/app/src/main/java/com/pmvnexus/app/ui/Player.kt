package com.pmvnexus.app.ui

import android.content.Context
import android.content.pm.ActivityInfo
import android.media.AudioManager
import android.view.WindowManager
import android.widget.FrameLayout
import androidx.activity.compose.BackHandler
import androidx.annotation.OptIn
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.media3.common.Player
import androidx.media3.common.VideoSize
import androidx.media3.common.util.UnstableApi
import androidx.media3.ui.PlayerView
import com.pmvnexus.app.MainActivity
import kotlinx.coroutines.delay

/**
 * 4.4.0: the app's player shown in place (a video page, full screen, the mini-player). The same
 * ExoPlayer moves between them. Touch (not TV): swipe up / down on one half for brightness and on
 * the other for the volume (My Settings -> Player: which side), double tap left / right to skip.
 */
@OptIn(UnstableApi::class)
@Composable
fun PlayerSurface(modifier: Modifier = Modifier, fullscreen: Boolean = false, controls: Boolean = true, onFullscreen: (() -> Unit)? = null) {
    val app = LocalApp.current
    val context = LocalContext.current
    val activity = context as? MainActivity
    val prefs = app.ui
    val tv = remember { isTv(context) }
    val audio = remember { context.getSystemService(Context.AUDIO_SERVICE) as AudioManager }
    var hint by remember { mutableStateOf("") }
    val player = app.playback.player
    val swipe = remember { floatArrayOf(0f, 0f) }    // [brightness (1) / volume (0), value at the start]
    LaunchedEffect(hint) { if (hint.isNotEmpty()) { delay(900); hint = "" } }

    Box(modifier.background(Color.Black)) {
        AndroidView(
            factory = { ctx ->
                lateinit var pv: PlayerView
                val frame = GestureFrame(ctx, gestures = !tv && prefs.gestures && controls,
                    onStart = { left ->
                        val brightness = left == (prefs.brightnessSide == "left")
                        swipe[0] = if (brightness) 1f else 0f
                        swipe[1] = if (brightness) {
                            val b = activity?.window?.attributes?.screenBrightness ?: -1f
                            if (b < 0f) 0.5f else b
                        } else {
                            audio.getStreamVolume(AudioManager.STREAM_MUSIC).toFloat() / audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC).coerceAtLeast(1)
                        }
                    },
                    onMove = { share ->
                        val value = (swipe[1] + share).coerceIn(0f, 1f)
                        if (swipe[0] == 1f) {
                            activity?.window?.let { w ->
                                val attrs = w.attributes
                                attrs.screenBrightness = value.coerceAtLeast(0.01f)
                                w.attributes = attrs
                            }
                            hint = "Brightness ${(value * 100).toInt()}%"
                        } else {
                            val max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
                            val level = (value * max).toInt().coerceIn(0, max)
                            audio.setStreamVolume(AudioManager.STREAM_MUSIC, level, 0)
                            hint = "Volume ${(level * 100) / max.coerceAtLeast(1)}%"
                        }
                    },
                    onDoubleTap = { third ->
                        val step = prefs.doubleTapSeek
                        val p = pv.player
                        if (step > 0 && p != null && third != 0) {
                            p.seekTo((p.currentPosition + third * step * 1000L).coerceAtLeast(0))
                            hint = if (third > 0) "+$step s" else "−$step s"
                            pv.post { pv.hideController() }
                        }
                    })
                pv = PlayerView(ctx).apply {
                    this.player = app.playback.player
                    useController = controls
                    controllerShowTimeoutMs = prefs.controllerTimeout * 1000
                    setShowBuffering(PlayerView.SHOW_BUFFERING_WHEN_PLAYING)
                    if (onFullscreen != null) {
                        setFullscreenButtonState(fullscreen)
                        setFullscreenButtonClickListener { onFullscreen() }
                    }
                    isFocusable = true
                    isFocusableInTouchMode = true
                    if (fullscreen) post { requestFocus() }   // the TV remote's keys go to the controls
                }
                frame.addView(pv, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
                frame
            },
            update = { frame ->
                val pv = frame.getChildAt(0) as PlayerView
                if (pv.player !== player) pv.player = player
                frame.gestures = !tv && prefs.gestures && controls
            },
            onRelease = { frame -> (frame.getChildAt(0) as? PlayerView)?.player = null },
            modifier = Modifier.fillMaxSize(),
        )
        if (hint.isNotEmpty()) {
            Text(hint, color = Color.White, style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.align(Alignment.Center).background(Color(0x99000000), MaterialTheme.shapes.small).padding(horizontal = 16.dp, vertical = 8.dp))
        }
        val err = app.playback.error
        if (err.isNotEmpty()) {
            Text(err, color = MaterialTheme.colorScheme.error, modifier = Modifier.align(Alignment.Center).background(Color(0xCC000000)).padding(16.dp))
        }
    }
}

/** Full screen: the playing video (or item, e.g. a downloaded one), immersive, turned to suit the video. */
@OptIn(UnstableApi::class)
@Composable
fun PlayerScreen(item: PlayItem?) {
    val app = LocalApp.current
    val nav = LocalNav.current
    val context = LocalContext.current
    val activity = context as? MainActivity
    val tv = remember { isTv(context) }
    LaunchedEffect(item) { if (item != null && app.playback.current?.id != item.id) app.playback.play(context, item) }
    BackHandler { nav.back() }

    DisposableEffect(Unit) {
        app.playback.fullscreen = true
        val window = activity?.window
        val controller = window?.let { WindowCompat.getInsetsController(it, it.decorView) }
        controller?.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        controller?.hide(WindowInsetsCompat.Type.systemBars())
        window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val before = activity?.requestedOrientation ?: ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        fun turn(size: VideoSize?) {
            if (tv || activity == null) return
            activity.requestedOrientation = when (app.ui.orientation) {
                "landscape" -> ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                "sensor" -> ActivityInfo.SCREEN_ORIENTATION_FULL_SENSOR
                "keep" -> before
                else -> if (size != null && size.width > 0 && size.height > size.width) ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT
                        else ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
            }
        }
        val p = app.playback.player
        turn(p?.videoSize?.takeIf { it.width > 0 })
        val listener = object : Player.Listener {
            override fun onVideoSizeChanged(videoSize: VideoSize) { if (videoSize.width > 0) turn(videoSize) }
        }
        p?.addListener(listener)
        onDispose {
            p?.removeListener(listener)
            app.playback.fullscreen = false
            controller?.show(WindowInsetsCompat.Type.systemBars())
            window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            window?.let { w ->
                val attrs = w.attributes
                attrs.screenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE
                w.attributes = attrs
            }
            if (activity != null) activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        }
    }
    Box(Modifier.fillMaxSize().background(Color.Black)) {
        PlayerSurface(Modifier.fillMaxSize(), fullscreen = true, onFullscreen = { nav.back() })
    }
}

/** The mini-player: what plays while you look elsewhere. Tap: back to its page; ×: stop. */
@Composable
fun MiniPlayer(modifier: Modifier = Modifier) {
    val app = LocalApp.current
    val nav = LocalNav.current
    val item = app.playback.current ?: return
    Surface(modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp), shape = MaterialTheme.shapes.medium,
        color = MaterialTheme.colorScheme.surfaceContainerHigh, shadowElevation = 6.dp) {
        Row(Modifier.clickable {
            if (item.online && item.track) nav.go(Route.Video(item.id, queue = item.queue)) else nav.go(Route.Player(item))
        }.height(64.dp), verticalAlignment = Alignment.CenterVertically) {
            PlayerSurface(Modifier.width(114.dp).aspectRatio(16f / 9f), controls = false)
            Text(item.title, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.weight(1f).padding(horizontal = 10.dp))
            val p = app.playback.player
            IconButton(onClick = { if (app.playback.playing) p?.pause() else p?.play() }) {
                Icon(if (app.playback.playing) Ic.Pause else Ic.Play, contentDescription = if (app.playback.playing) "Pause" else "Play")
            }
            IconButton(onClick = { app.playback.stop() }) { Icon(Ic.X, contentDescription = "Stop") }
        }
    }
}

/** A video in place on its page (16:9, or the video's own shape up to the screen's height). */
@Composable
fun InlinePlayer(modifier: Modifier = Modifier) {
    val nav = LocalNav.current
    val app = LocalApp.current
    PlayerSurface(modifier.fillMaxWidth().aspectRatio(16f / 9f), onFullscreen = {
        app.playback.current?.let { nav.go(Route.Player(it)) }
    })
}

/** A spacer the size of the mini-player, for lists that end under it. */
@Composable
fun MiniPlayerGap() {
    val app = LocalApp.current
    if (app.playback.showMini) Box(Modifier.size(72.dp))
}
