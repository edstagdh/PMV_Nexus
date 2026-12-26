package com.pmvnexus.app.ui

import android.content.Context
import android.content.pm.ActivityInfo
import android.media.AudioManager
import android.view.WindowManager
import android.widget.FrameLayout
import androidx.annotation.OptIn
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.media3.common.MediaItem
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.ui.PlayerView
import com.pmvnexus.app.MainActivity
import com.pmvnexus.app.NexusApp
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * The native player (Media3 / ExoPlayer, the phone's own decoders): streams from the server with the
 * session (seeking works), or plays the file saved on this device. Touch: swipe up / down on the left
 * half for brightness, on the right half for the phone's volume; tap shows the controls. TV: the
 * remote's buttons. Where you are is saved here and on the server (the browser continues there too).
 */
@OptIn(UnstableApi::class)
@Composable
fun PlayerScreen(app: NexusApp, activity: MainActivity, item: PlayItem, onBack: () -> Unit) {
    val context = LocalContext.current
    val tv = remember { isTv(context) }
    val audio = remember { context.getSystemService(Context.AUDIO_SERVICE) as AudioManager }
    var hint by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }

    val player = remember(item) {
        val http = OkHttpDataSource.Factory(app.api.client)
        val data = DefaultDataSource.Factory(context, http)   // http(s) through OkHttp, file:// from the device
        ExoPlayer.Builder(context)
            .setMediaSourceFactory(DefaultMediaSourceFactory(data))
            .build()
            .apply {
                setMediaItem(MediaItem.fromUri(item.uri), item.startMs)
                prepare()
                playWhenReady = true
            }
    }

    fun savePosition() {
        val pos = player.currentPosition
        val dur = player.duration
        if (dur <= 0) return
        val done = pos >= dur * 0.95
        app.prefs.setPosition(item.id, if (done) 0L else pos)
        if (app.prefs.signedIn) app.scope.launch { runCatching { app.api.savePosition(item.id, pos / 1000.0, dur / 1000.0) } }   // outlives this screen
    }

    // full screen, landscape on phones; the screen stays on while this is open
    DisposableEffect(player) {
        val window = activity.window
        val controller = WindowCompat.getInsetsController(window, window.decorView)
        controller.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        controller.hide(WindowInsetsCompat.Type.systemBars())
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val orientation = activity.requestedOrientation
        if (!tv) activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        val listener = object : Player.Listener {
            override fun onPlayerError(e: androidx.media3.common.PlaybackException) {
                error = if (item.online) "Can't play this from the server (${e.errorCodeName})" else "Can't play this file (${e.errorCodeName})"
            }
            override fun onPlaybackStateChanged(state: Int) {
                if (state == Player.STATE_ENDED) {
                    app.prefs.setPosition(item.id, 0L)
                    onBack()
                }
            }
        }
        player.addListener(listener)
        onDispose {
            savePosition()
            player.removeListener(listener)
            player.release()
            controller.show(WindowInsetsCompat.Type.systemBars())
            window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            val attrs = window.attributes
            attrs.screenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE
            window.attributes = attrs
            activity.requestedOrientation = orientation
        }
    }
    // where you are, every 15 seconds
    LaunchedEffect(Unit) {
        while (true) {
            delay(15_000)
            if (player.isPlaying) savePosition()
        }
    }
    LaunchedEffect(hint) { if (hint.isNotEmpty()) { delay(900); hint = "" } }

    // a swipe's starting point: which half, and the brightness / volume then
    val swipe = remember { floatArrayOf(0f, 0f) }   // [left half (1) / right (0), value at the start]
    Box(Modifier.fillMaxSize().background(Color.Black)) {
        AndroidView(
            factory = { ctx ->
                GestureFrame(
                    ctx,
                    gestures = !tv,
                    onStart = { left ->
                        swipe[0] = if (left) 1f else 0f
                        swipe[1] = if (left) {
                            val b = activity.window.attributes.screenBrightness
                            if (b < 0f) 0.5f else b
                        } else {
                            audio.getStreamVolume(AudioManager.STREAM_MUSIC).toFloat() /
                                audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC).coerceAtLeast(1)
                        }
                    },
                    onMove = { share ->
                        val value = (swipe[1] + share).coerceIn(0f, 1f)
                        if (swipe[0] == 1f) {
                            val attrs = activity.window.attributes
                            attrs.screenBrightness = value.coerceAtLeast(0.01f)
                            activity.window.attributes = attrs
                            hint = "Brightness ${(value * 100).toInt()}%"
                        } else {
                            val max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
                            val level = (value * max).toInt().coerceIn(0, max)
                            audio.setStreamVolume(AudioManager.STREAM_MUSIC, level, 0)
                            hint = "Volume ${(level * 100) / max.coerceAtLeast(1)}%"
                        }
                    },
                ).apply {
                    addView(
                        PlayerView(ctx).apply {
                            this.player = player
                            useController = true
                            setShowBuffering(PlayerView.SHOW_BUFFERING_WHEN_PLAYING)
                            isFocusable = true
                            isFocusableInTouchMode = true
                            post { requestFocus() }   // the TV remote's keys go to the player's controls
                        },
                        FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT),
                    )
                }
            },
            modifier = Modifier.fillMaxSize(),
        )
        if (hint.isNotEmpty()) {
            Text(hint, color = Color.White, style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.align(Alignment.Center).background(Color(0x99000000)).padding(horizontal = 16.dp, vertical = 8.dp))
        }
        if (error.isNotEmpty()) {
            Text(error, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyLarge,
                modifier = Modifier.align(Alignment.Center).background(Color(0xCC000000)).padding(16.dp))
        }
    }
}
