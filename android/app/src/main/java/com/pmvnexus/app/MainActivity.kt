package com.pmvnexus.app

import android.os.Bundle
import android.os.SystemClock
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
    private var stoppedAt = 0L

    val app: NexusApp get() = application as NexusApp

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        locked.value = app.prefs.hasPin
        applySecureWindow()
        setContent { NexusTheme { AppUi(app, this) } }
    }

    /** Out of the recent-apps preview and screenshots (Settings -> App lock). */
    fun applySecureWindow() {
        if (app.prefs.secureWindow) window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
    }

    override fun onStop() {
        super.onStop()
        stoppedAt = SystemClock.elapsedRealtime()
    }

    override fun onStart() {
        super.onStart()
        val p = app.prefs
        if (p.hasPin && stoppedAt > 0 && SystemClock.elapsedRealtime() - stoppedAt >= p.lockAfterMs) locked.value = true
    }
}
