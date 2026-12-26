package com.pmvnexus.app

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONObject

/** 4.4.0: who is signed in and what they may do (GET /api/auth/status: id, username, role, permissions). */
class Session(private val api: Api) {
    var user by mutableStateOf<JSONObject?>(null)
        private set

    /** The library summary (counts, filter options, features) -- from the live updates or loaded once. */
    var summary by mutableStateOf<JSONObject?>(null)

    val username: String get() = user.str("username")
    val role: String get() = user.str("role")
    val isAdmin: Boolean get() = can("*")

    fun can(permission: String): Boolean {
        val perms = user.strs("permissions")
        return "*" in perms || permission in perms
    }

    fun canAny(vararg permissions: String): Boolean = permissions.any { can(it) }

    /** A feature switched off in Server Settings is hidden everywhere (summary.features). */
    fun featureOn(name: String): Boolean = summary?.optJSONObject("features")?.let { f -> !f.has(name) || f.optBoolean(name, true) } ?: true

    /** -> true when signed in. Throws when the server can't be reached. */
    suspend fun refresh(): Boolean {
        return try {
            val r = api.get("/api/auth/status")
            user = r.obj("user")
            user != null
        } catch (e: ApiException) {
            if (e.status == 401) { user = null; false } else throw e
        }
    }

    suspend fun loadSummary() {
        runCatching { summary = api.get("/api/library/summary") }
    }

    // ---- performer badges (GET /api/performers/badges): gender colours and your favourites
    var genders by mutableStateOf(JSONObject())
        private set
    var favorites by mutableStateOf<Set<String>>(emptySet())
        private set

    suspend fun loadBadges() {
        runCatching {
            val r = api.get("/api/performers/badges")
            genders = r.obj("genders") ?: JSONObject()
            favorites = r.strs("favorites").map { fold(it) }.toSet()
        }
    }

    /** "female" / "male" / "trans" / "unknown". */
    fun gender(name: String): String = genders.str(fold(name), "unknown")
    fun isFavorite(name: String): Boolean = fold(name) in favorites
    fun setFavorite(name: String, on: Boolean) {
        favorites = if (on) favorites + fold(name) else favorites - fold(name)
    }

    fun clear() {
        user = null
        summary = null
        genders = JSONObject()
        favorites = emptySet()
    }

    companion object {
        fun fold(name: String): String = name.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ").lowercase()
    }
}
