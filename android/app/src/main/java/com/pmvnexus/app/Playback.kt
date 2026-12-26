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
    /** 4.6.0: what the on-screen controls get: the player without track choosing (the gear had an
     *  "Audio" entry with nothing to choose); speed and the loop button stay. */
    var viewPlayer by mutableStateOf<Player?>(null)
        private set
    /** 4.6.0: "Are you still there?" -- asked after a long time playing without a touch. */
    var askStillThere by mutableStateOf(false)
    private var lastTouch = System.currentTimeMillis()
    /** Information about videos in queues (title, thumbnail…), by id, from the lists they came from. */
    val known = HashMap<String, org.json.JSONObject>()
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
    private var wasPlaying = false
    /** 4.6.0: turned face down while playing -> pause (as Android silences a call). */
    private val faceDown = FaceDown(app) { player?.pause() }
    /** This app's "tab" for Currently Playing (POST /api/now-playing). */
    private val tab = "android-" + java.util.UUID.randomUUID().toString().replace("-", "").take(16)

    private val listener = object : Player.Listener {
        override fun onIsPlayingChanged(isPlaying: Boolean) {
            playing = isPlaying
            report()
            faceDown.watch(isPlaying && app.ui.faceDownPause)
            if (isPlaying && !wasPlaying) lastTouch = System.currentTimeMillis()   // a new stretch of playing
            wasPlaying = isPlaying
        }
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
        viewPlayer = object : androidx.media3.common.ForwardingPlayer(p) {
            override fun getAvailableCommands(): Player.Commands =
                super.getAvailableCommands().buildUpon().remove(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS).build()
            override fun isCommandAvailable(command: Int): Boolean =
                command != Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS && super.isCommandAvailable(command)
        }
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
                val limit = app.ui.stillThereMinutes * 60_000L
                if (limit > 0 && player?.isPlaying == true && !askStillThere && System.currentTimeMillis() - lastTouch > limit) askStillThere = true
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

    /** The screen was touched (or a remote key pressed): someone is there. */
    fun touched() { lastTouch = System.currentTimeMillis() }

    fun stillThere(yes: Boolean) {
        askStillThere = false
        lastTouch = System.currentTimeMillis()
        if (!yes) player?.pause()
    }

    /** 4.6.0: the queue after this video (a playlist, related videos) changed on the page. */
    fun setQueue(queue: List<String>) { current = current?.copy(queue = queue) }
    fun clearPlaylist() { current = current?.copy(queue = emptyList(), queueName = "") }

    /** 4.6.0: the device's playlist -- jump to, remove from or move within what plays. */
    fun playlistJump(id: String) {
        val p = player ?: return
        val i = current?.playlist?.indexOfFirst { it.id == id } ?: -1
        if (i >= 0) { p.seekTo(i, 0L); p.play() }
    }
    fun playlistRemove(id: String) {
        val p = player ?: return
        val item = current ?: return
        val i = item.playlist.indexOfFirst { it.id == id }
        if (i < 0 || item.id == id) return
        p.removeMediaItem(i)
        current = item.copy(playlist = item.playlist.filterNot { it.id == id })
    }
    fun playlistMove(id: String, by: Int) {
        val p = player ?: return
        val item = current ?: return
        val list = item.playlist.toMutableList()
        val i = list.indexOfFirst { it.id == id }; val j = i + by
        if (i < 0 || j !in list.indices) return
        p.moveMediaItem(i, j)
        list.add(j, list.removeAt(i))
        current = item.copy(playlist = list)
    }

    fun release() {
        faceDown.watch(false)
        stop()
        player?.removeListener(listener)
        player?.release()
        player = null
        viewPlayer = null
    }

    /** The mini-player shows: something plays (or is paused) and no page shows it in place. */
    val showMini: Boolean get() = current != null && onPage != current?.id && !fullscreen
}


/**
 * 4.6.0: notices the phone turned face down (screen to the table) while a video plays, the way Android
 * silences a ringing call. Listens to the accelerometer only while playing (My Settings -> Player).
 * Lying face down already when playing starts doesn't count: it has to be turned over.
 */
class FaceDown(context: Context, private val onFaceDown: () -> Unit) : android.hardware.SensorEventListener {
    private val sensors = context.getSystemService(Context.SENSOR_SERVICE) as android.hardware.SensorManager
    private val accel = sensors.getDefaultSensor(android.hardware.Sensor.TYPE_ACCELEROMETER)
    private var on = false
    private var wasUp = false
    private var downSince = 0L

    fun watch(yes: Boolean) {
        if (yes == on || accel == null) return
        on = yes
        wasUp = false
        downSince = 0L
        if (yes) sensors.registerListener(this, accel, android.hardware.SensorManager.SENSOR_DELAY_NORMAL)
        else sensors.unregisterListener(this)
    }

    override fun onSensorChanged(e: android.hardware.SensorEvent) {
        val (x, y, z) = Triple(e.values[0], e.values[1], e.values[2])
        val down = z < -8.0f && kotlin.math.abs(x) < 3f && kotlin.math.abs(y) < 3f
        if (!down) { if (z > -4f) wasUp = true; downSince = 0L; return }
        if (!wasUp) return
        val now = android.os.SystemClock.elapsedRealtime()
        if (downSince == 0L) downSince = now
        else if (now - downSince > 600) { wasUp = false; downSince = 0L; onFaceDown() }
    }

    override fun onAccuracyChanged(sensor: android.hardware.Sensor?, accuracy: Int) {}
}
