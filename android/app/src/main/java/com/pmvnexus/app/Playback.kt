package com.pmvnexus.app

import android.content.Context
import androidx.annotation.OptIn
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import com.pmvnexus.app.ui.PlayItem
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

/**
 * 4.4.0: the app's one player (Media3 / ExoPlayer, the device's own decoders). A video page shows
 * it in place, full screen is the same player (no reload), and leaving a page while it plays keeps
 * it going in the mini-player. Where you are is saved on the device and on the server every 15 s
 * and when the video changes or stops (the browser continues there too).
 */
@OptIn(UnstableApi::class)
class Playback(private val app: NexusApp) {
    var player by mutableStateOf<ExoPlayer?>(null)
        private set
    var current by mutableStateOf<PlayItem?>(null)
        private set
    var playing by mutableStateOf(false)
        private set
    var error by mutableStateOf("")
        private set
    /** The page that shows the player in place is open (else a playing video goes to the mini-player). */
    var onPage by mutableStateOf("")
    var fullscreen by mutableStateOf(false)
    /** Called when a video ends and autoplay picks the next one (the page opens it). */
    var onNext: ((String) -> Unit)? = null
    private var ticker: Job? = null
    /** This app's "tab" for Currently Playing (POST /api/now-playing). */
    private val tab = "android-" + java.util.UUID.randomUUID().toString().replace("-", "").take(16)

    private val listener = object : Player.Listener {
        override fun onIsPlayingChanged(isPlaying: Boolean) { playing = isPlaying; report() }
        override fun onPlayerError(e: PlaybackException) {
            error = "Can't play this (${e.errorCodeName})"
        }
        // 4.5.0: the device's playlist moved on to its next video
        override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
            val item = current ?: return
            if (item.playlist.isEmpty() || mediaItem == null || mediaItem.mediaId == item.id) return
            if (reason == Player.MEDIA_ITEM_TRANSITION_REASON_AUTO || reason == Player.MEDIA_ITEM_TRANSITION_REASON_REPEAT) app.prefs.setPosition(item.id, 0L)
            val next = item.playlist.firstOrNull { it.id == mediaItem.mediaId } ?: return
            current = next.copy(playlist = item.playlist)
            report()
        }
        override fun onPlaybackStateChanged(state: Int) {
            if (state != Player.STATE_ENDED) return
            val item = current ?: return
            if (item.track) app.prefs.setPosition(item.id, 0L)
            savePosition(ended = true)
            val next = item.queue.firstOrNull()
            if (next != null && app.ui.autoplayNext) onNext?.invoke(next)
        }
    }

    fun ensure(context: Context): ExoPlayer {
        player?.let { return it }
        val http = OkHttpDataSource.Factory(app.api.client)
        val data = DefaultDataSource.Factory(context.applicationContext, http)   // http(s) through OkHttp, file:// from the device
        val p = ExoPlayer.Builder(context.applicationContext)
            .setMediaSourceFactory(DefaultMediaSourceFactory(data))
            .setSeekBackIncrementMs(app.ui.seekStep * 1000L)
            .setSeekForwardIncrementMs(app.ui.seekStep * 1000L)
            .setHandleAudioBecomingNoisy(true)
            .build()
        p.addListener(listener)
        player = p
        return p
    }

    /** Plays item (the same video already loaded just carries on). */
    fun play(context: Context, item: PlayItem, autoStart: Boolean = true) {
        val p = ensure(context)
        if (current?.id == item.id && current?.uri == item.uri && p.mediaItemCount > 0 && current?.playlist == item.playlist) {
            current = item     // a new queue, same video
            if (autoStart && !p.isPlaying && p.playbackState != Player.STATE_ENDED) p.play()
            return
        }
        savePosition()
        endLive()
        error = ""
        current = item
        fun media(i: PlayItem) = MediaItem.Builder().setUri(i.uri).setMediaId(i.id).apply { if (i.hls) setMimeType(MimeTypes.APPLICATION_M3U8) }.build()
        if (item.playlist.isNotEmpty()) {
            // 4.5.0: the device's playlist as the player's own list (its next / previous buttons work, it carries on by itself)
            val start = item.playlist.indexOfFirst { it.id == item.id }.coerceAtLeast(0)
            p.setMediaItems(item.playlist.map { media(it) }, start, item.startMs.coerceAtLeast(0))
            p.repeatMode = if (app.ui.offlineLoop) Player.REPEAT_MODE_ALL else Player.REPEAT_MODE_OFF
        } else {
            p.setMediaItem(media(item), item.startMs.coerceAtLeast(0))
            p.repeatMode = if (app.ui.loop) Player.REPEAT_MODE_ONE else Player.REPEAT_MODE_OFF
        }
        p.setPlaybackSpeed(app.ui.speed)
        p.volume = if (app.ui.startMuted) 0f else 1f
        p.prepare()
        p.playWhenReady = autoStart
        startTicker()
    }

    private fun startTicker() {
        ticker?.cancel()
        ticker = app.scope.launch {
            report()
            while (isActive) {
                delay(15_000)
                if (player?.isPlaying == true) savePosition()
                report()
            }
        }
    }

    fun savePosition(ended: Boolean = false) {
        val p = player ?: return
        val item = current ?: return
        if (!item.track) return
        val dur = p.duration
        if (dur == C.TIME_UNSET || dur <= 0) return
        val pos = if (ended) dur else p.currentPosition
        val done = pos >= dur * 0.95
        app.prefs.setPosition(item.id, if (done) 0L else pos)
        if (app.prefs.signedIn && item.online) app.scope.launch { runCatching { app.api.savePosition(item.id, pos / 1000.0, dur / 1000.0) } }
    }

    /** Tells Currently Playing what plays here (nothing when paused or stopped). */
    private fun report(stopped: Boolean = false) {
        val item = current
        // 4.5.0: Radar videos ("radar:<id>") and videos saved on this device count too
        val id = if (!stopped && item != null && (item.track || item.id.startsWith("radar:")) && player?.isPlaying == true) item.id else null
        if (!app.prefs.signedIn || !app.session.can("library.stream")) return
        app.scope.launch { runCatching { app.api.post("/api/now-playing", jo("tab" to tab, "item_id" to id)) } }
    }

    private fun endLive() {
        val sid = current?.liveSession.orEmpty()
        if (sid.isNotEmpty()) app.scope.launch { runCatching { app.api.delete("/api/live/${Api.enc(sid)}") } }
    }

    /** Stops and forgets the video (the mini-player's ×, signing out). */
    fun stop() {
        savePosition()
        report(stopped = true)
        endLive()
        ticker?.cancel()
        player?.stop()
        player?.clearMediaItems()
        current = null
        playing = false
        fullscreen = false
    }

    fun release() {
        stop()
        player?.removeListener(listener)
        player?.release()
        player = null
    }

    /** The mini-player shows: something plays (or is paused) and no page shows it in place. */
    val showMini: Boolean get() = current != null && onPage != current?.id && !fullscreen
}
