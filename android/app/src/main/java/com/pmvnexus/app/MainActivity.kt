package com.pmvnexus.app

import android.app.PictureInPictureParams
import android.content.res.Configuration
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.util.Rational
import android.view.WindowManager
import androidx.activity.compose.setContent
import androidx.compose.runtime.mutableStateOf
import androidx.fragment.app.FragmentActivity
import com.pmvnexus.app.ui.AppUi
import com.pmvnexus.app.ui.NexusTheme

/** One activity for phones, tablets and TVs (a FragmentActivity: the fingerprint prompt needs it). */
class MainActivity : FragmentActivity() {
    /** The app lock is showing. */
    val locked = mutableStateOf(false)
    /** 4.4.0: picture-in-picture (only the video shows). */
    val inPip = mutableStateOf(false)
    /** 4.4.0: an address shared to the app (to add to the library). */
    val shared = mutableStateOf<String?>(null)
    private var stoppedAt = 0L

    val app: NexusApp get() = application as NexusApp

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        locked.value = app.prefs.hasPin
        applySecureWindow()
        takeShare(intent)
        setContent {
            // 4.6.0: the screen stays on while a video plays (page, full screen or mini-player; My Settings -> Player)
            val playing = app.playback.playing
            androidx.compose.runtime.LaunchedEffect(playing) {
                if (playing && app.ui.keepScreenOn) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
            NexusTheme(app.ui) { AppUi(app, this) }
        }
    }

    /** 4.6.0: any touch or key: someone is there (the "Are you still there?" question waits). */
    override fun onUserInteraction() {
        super.onUserInteraction()
        app.playback.touched()
    }

    override fun onNewIntent(intent: android.content.Intent) {
        super.onNewIntent(intent)
        takeShare(intent)
    }

    private fun takeShare(intent: android.content.Intent?) {
        if (intent?.action != android.content.Intent.ACTION_SEND) return
        val text = intent.getStringExtra(android.content.Intent.EXTRA_TEXT) ?: return
        shared.value = Regex("https?://\\S+").find(text)?.value
    }

    /** Out of the recent-apps preview and screenshots (Settings -> App lock). */
    fun applySecureWindow() {
        if (app.prefs.secureWindow) window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
    }

    /** 4.4.0: leaving the app while a video plays full screen keeps it in a small window (My Settings -> Player). */
    override fun onUserLeaveHint() {
        super.onUserLeaveHint()
        val pb = app.playback
        if (app.ui.pip && pb.fullscreen && pb.playing && !app.prefs.hasPin && packageManager.hasSystemFeature("android.software.picture_in_picture")) {
            val size = pb.player?.videoSize
            val ratio = if (size != null && size.width > 0 && size.height > 0)
                Rational(size.width, size.height).let { r -> if (r.toFloat() > 2.39f) Rational(239, 100) else if (r.toFloat() < 0.42f) Rational(42, 100) else r }
            else Rational(16, 9)
            runCatching { enterPictureInPictureMode(PictureInPictureParams.Builder().setAspectRatio(ratio).build()) }
        }
    }

    override fun onPictureInPictureModeChanged(isInPictureInPictureMode: Boolean, newConfig: Configuration) {
        super.onPictureInPictureModeChanged(isInPictureInPictureMode, newConfig)
        inPip.value = isInPictureInPictureMode
    }

    override fun onStop() {
        super.onStop()
        stoppedAt = SystemClock.elapsedRealtime()
        app.live.stop()
        app.playback.savePosition()
        // a video playing in the background stops unless it's in picture-in-picture
        if (!inPip.value && Build.VERSION.SDK_INT >= 24 && !isInPictureInPictureMode) app.playback.player?.pause()
    }

    override fun onStart() {
        super.onStart()
        val p = app.prefs
        if (p.hasPin && stoppedAt > 0 && SystemClock.elapsedRealtime() - stoppedAt >= p.lockAfterMs) locked.value = true
        app.live.start(app.scope)
    }
}
