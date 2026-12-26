package com.pmvnexus.app.ui

import androidx.annotation.OptIn
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.PlayerView
import kotlinx.coroutines.delay

/**
 * 4.6.0: a video's short preview over its thumbnail, with its own small player (made when shown,
 * released when gone; a preview is a few seconds of small video, so it costs little).
 *  - loop = true: plays over and over (the Mosaic's tapped poster);
 *  - loop = false: the thumbnail for `pause` ms, then fades to the preview, plays it once, fades back,
 *    and again (the Connections panel).
 * A video without a preview just keeps its thumbnail.
 */
@OptIn(UnstableApi::class)
@Composable
fun PreviewOver(thumb: String?, preview: String, modifier: Modifier = Modifier, loop: Boolean = true, sound: Boolean = false, pause: Long = 1500) {
    val app = LocalApp.current
    val context = LocalContext.current
    var showing by remember(preview) { mutableStateOf(loop) }
    var failed by remember(preview) { mutableStateOf(false) }
    var ended by remember(preview) { mutableStateOf(0) }
    val player = remember(preview) {
        ExoPlayer.Builder(context.applicationContext)
            .setMediaSourceFactory(DefaultMediaSourceFactory(DefaultDataSource.Factory(context.applicationContext, OkHttpDataSource.Factory(app.api.client))))
            .build().apply {
                volume = if (sound) 1f else 0f
                repeatMode = if (loop) Player.REPEAT_MODE_ONE else Player.REPEAT_MODE_OFF
                setMediaItem(MediaItem.fromUri(preview))
                addListener(object : Player.Listener {
                    override fun onPlayerError(error: PlaybackException) { failed = true }
                    override fun onPlaybackStateChanged(state: Int) { if (state == Player.STATE_ENDED) ended++ }
                })
                prepare()
                playWhenReady = loop
            }
    }
    DisposableEffect(player) { onDispose { player.release() } }
    LaunchedEffect(player, sound) { player.volume = if (sound) 1f else 0f }
    if (!loop) LaunchedEffect(player) {
        while (true) {
            delay(pause)
            player.seekTo(0); player.play(); showing = true
            val seen = ended
            var waited = 0L
            while (ended == seen && waited < 15_000) { delay(200); waited += 200 }
            showing = false
            delay(400)   // the fade back
        }
    }
    val alpha by animateFloatAsState(if (showing && !failed) 1f else 0f, tween(400), label = "preview")
    Box(modifier) {
        Thumb(thumb, Modifier.fillMaxSize())
        if (!failed) AndroidView(
            factory = { ctx -> PlayerView(ctx).apply {
                useController = false
                resizeMode = AspectRatioFrameLayout.RESIZE_MODE_ZOOM
                setShutterBackgroundColor(android.graphics.Color.TRANSPARENT)
                this.player = player
            } },
            update = { it.player = player },
            onRelease = { it.player = null },
            modifier = Modifier.fillMaxSize().alpha(alpha),
        )
    }
}
