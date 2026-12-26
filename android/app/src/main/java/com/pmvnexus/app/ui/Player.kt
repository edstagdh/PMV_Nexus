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
fun PlayerSurface(modifier: Modifier = Modifier, fullscreen: Boolean = false, controls: Boolean = true, onFullscreen: (() -> Unit)? = null,
                  onSwipe: ((Int) -> Unit)? = null) {
    val app = LocalApp.current
    val context = LocalContext.current
    val activity = context as? MainActivity
    val prefs = app.ui
    val tv = remember { isTv(context) }
    val audio = remember { context.getSystemService(Context.AUDIO_SERVICE) as AudioManager }
    var hint by remember { mutableStateOf("") }
    val player = app.playback.viewPlayer   // 4.6.0: without the gear's empty "Audio" entry
    val playlist = app.playback.current?.playlist.orEmpty().isNotEmpty()
    val swipe = remember { floatArrayOf(0f, 0f) }    // [brightness (1) / volume (0), value at the start]
    LaunchedEffect(hint) { if (hint.isNotEmpty()) { delay(900); hint = "" } }

    Box(modifier.background(Color.Black)) {
        AndroidView(
            factory = { ctx ->
                lateinit var pv: PlayerView
                val frame = GestureFrame(ctx, gestures = !tv && controls && (prefs.gestures || onSwipe != null),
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
                frame.onSwipe = onSwipe
                pv = PlayerView(ctx).apply {
                    this.player = app.playback.viewPlayer
                    useController = controls
                    controllerShowTimeoutMs = prefs.controllerTimeout * 1000
                    setShowBuffering(PlayerView.SHOW_BUFFERING_WHEN_PLAYING)
                    // 4.6.0: the loop button (this video; a playlist: all of it too), and shuffle for a playlist
                    setRepeatToggleModes(androidx.media3.common.util.RepeatModeUtil.REPEAT_TOGGLE_MODE_ONE or
                        if (playlist) androidx.media3.common.util.RepeatModeUtil.REPEAT_TOGGLE_MODE_ALL else 0)
                    setShowShuffleButton(playlist)
                    setShowSubtitleButton(false)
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
                frame.onSwipe = onSwipe
                frame.gestures = !tv && controls && (prefs.gestures || onSwipe != null)
                pv.setShowShuffleButton(playlist)
                pv.setRepeatToggleModes(androidx.media3.common.util.RepeatModeUtil.REPEAT_TOGGLE_MODE_ONE or
                    if (playlist) androidx.media3.common.util.RepeatModeUtil.REPEAT_TOGGLE_MODE_ALL else 0)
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
            window?.let { w ->
                val attrs = w.attributes
                attrs.screenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE
                w.attributes = attrs
            }
            if (activity != null) activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        }
    }
    var showQueue by remember { mutableStateOf(false) }
    Box(Modifier.fillMaxSize().background(Color.Black)) {
        PlayerSurface(Modifier.fillMaxSize(), fullscreen = true, onFullscreen = { nav.back() })
        // 4.6.0: the device's playlist: what plays, and what's next
        val cur = app.playback.current
        if (cur != null && cur.playlist.isNotEmpty() && !tv) {
            Surface(onClick = { showQueue = true }, shape = MaterialTheme.shapes.small, color = Color(0x99000000), contentColor = Color.White,
                modifier = Modifier.align(Alignment.TopEnd).padding(12.dp)) {
                Row(Modifier.padding(horizontal = 10.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Ic.Playlist, null, Modifier.size(18.dp))
                    Text("  ${cur.playlist.indexOfFirst { it.id == cur.id } + 1} / ${cur.playlist.size}", style = MaterialTheme.typography.labelLarge)
                }
            }
        }
    }
    if (showQueue) DeviceQueueSheet(onDismiss = { showQueue = false })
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
        }.height(96.dp), verticalAlignment = Alignment.CenterVertically) {   // 4.6.0: half as high again
            PlayerSurface(Modifier.width(171.dp).aspectRatio(16f / 9f), controls = false)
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
    val full = { app.playback.current?.let { nav.go(Route.Player(it)) }; Unit }
    // 4.6.0: swipe the player down -> it goes on in the mini-player (as YouTube's app); up -> full screen
    PlayerSurface(modifier.fillMaxWidth().aspectRatio(16f / 9f), onFullscreen = full,
        onSwipe = if (app.ui.swipeToMini) { dir -> if (dir > 0) nav.back() else full() } else null)
}

/** A spacer the size of the mini-player, for lists that end under it. */
@Composable
fun MiniPlayerGap() {
    val app = LocalApp.current
    if (app.playback.showMini) Box(Modifier.size(104.dp))
}


/** 4.6.0: the device's playlist while it plays: jump to a video, take it out, move it up or down. */
@Composable
fun DeviceQueueSheet(onDismiss: () -> Unit) {
    val app = LocalApp.current
    val cur = app.playback.current ?: return
    androidx.compose.material3.AlertDialog(onDismissRequest = onDismiss, title = { Text("Playing from this device") },
        text = {
            androidx.compose.foundation.lazy.LazyColumn(Modifier.height(420.dp)) {
                items(cur.playlist.size, key = { cur.playlist[it].id }) { i ->
                    val it = cur.playlist[i]
                    val now = it.id == cur.id
                    Row(Modifier.fillMaxWidth().clickable { app.playback.playlistJump(it.id) }.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(if (now) "▶" else "${i + 1}", modifier = Modifier.width(28.dp), color = if (now) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
                        Text(it.title, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f),
                            color = if (now) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface, style = MaterialTheme.typography.bodyMedium)
                        IconButton(onClick = { app.playback.playlistMove(it.id, -1) }, enabled = i > 0) { Icon(Ic.ArrowUp, "Earlier") }
                        IconButton(onClick = { app.playback.playlistMove(it.id, 1) }, enabled = i < cur.playlist.size - 1) { Icon(Ic.ArrowDown, "Later") }
                        IconButton(onClick = { app.playback.playlistRemove(it.id) }, enabled = !now) { Icon(Ic.X, "Take out") }
                    }
                }
            }
        },
        confirmButton = { androidx.compose.material3.TextButton(onClick = onDismiss) { Text("Close") } })
}
