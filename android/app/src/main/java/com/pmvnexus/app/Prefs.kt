package com.pmvnexus.app

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONObject

/** What the app keeps (private to the app): the server, the session, the app lock and where you were in each video. */
class Prefs(context: Context) {
    private val sp: SharedPreferences = context.getSharedPreferences("pmv_nexus", Context.MODE_PRIVATE)

    var server: String
        get() = sp.getString("server", "") ?: ""
        set(v) = sp.edit().putString("server", v).apply()
    var username: String
        get() = sp.getString("username", "") ?: ""
        set(v) = sp.edit().putString("username", v).apply()
    var signedIn: Boolean
        get() = sp.getBoolean("signed_in", false)
        set(v) = sp.edit().putBoolean("signed_in", v).apply()
    var cookies: String
        get() = sp.getString("cookies", "[]") ?: "[]"
        set(v) = sp.edit().putString("cookies", v).apply()

    // ---- app lock
    var pinHash: String
        get() = sp.getString("pin_hash", "") ?: ""
        set(v) = sp.edit().putString("pin_hash", v).apply()
    var pinSalt: String
        get() = sp.getString("pin_salt", "") ?: ""
        set(v) = sp.edit().putString("pin_salt", v).apply()
    val hasPin: Boolean get() = pinHash.isNotEmpty()
    var biometric: Boolean
        get() = sp.getBoolean("biometric", false)
        set(v) = sp.edit().putBoolean("biometric", v).apply()
    /** How long the app may be in the background before it locks again (0 = at once). */
    var lockAfterMs: Long
        get() = sp.getLong("lock_after_ms", 0L)
        set(v) = sp.edit().putLong("lock_after_ms", v).apply()
    /** Keeps the app out of the recent-apps preview and screenshots. */
    var secureWindow: Boolean
        get() = sp.getBoolean("secure_window", true)
        set(v) = sp.edit().putBoolean("secure_window", v).apply()

    // ---- where you were in a video (ms), on this device
    fun position(id: String): Long = runCatching { JSONObject(sp.getString("positions", "{}") ?: "{}").optLong(id, 0L) }.getOrDefault(0L)
    fun setPosition(id: String, ms: Long) {
        val o = runCatching { JSONObject(sp.getString("positions", "{}") ?: "{}") }.getOrDefault(JSONObject())
        if (ms <= 0L) o.remove(id) else o.put(id, ms)
        sp.edit().putString("positions", o.toString()).apply()
    }
}
