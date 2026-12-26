package com.pmvnexus.app

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit

class ApiException(message: String, val status: Int = 0) : IOException(message)

/** One video of the library, as the list shows it. */
data class VideoItem(
    val id: String,
    val title: String,
    val creator: String,
    val performers: List<String>,
    val duration: String,
    val resolution: String,
    val thumbVersion: String,
    val watchPos: Double,
    val watchDur: Double,
) {
    val watchedShare: Float get() = if (watchDur > 0) (watchPos / watchDur).toFloat().coerceIn(0f, 1f) else 0f

    fun toJson(): JSONObject = JSONObject()
        .put("id", id).put("title", title).put("creator", creator).put("performers", JSONArray(performers))
        .put("duration", duration).put("resolution", resolution).put("thumbVersion", thumbVersion)

    companion object {
        /** The first of these keys with a real value ("" when none). */
        private fun text(o: JSONObject, vararg keys: String): String {
            for (k in keys) {
                if (!o.has(k) || o.isNull(k)) continue
                val v = o.opt(k)?.toString().orEmpty()
                if (v.isNotBlank()) return v
            }
            return ""
        }

        fun fromJson(o: JSONObject): VideoItem {
            val perf = o.optJSONArray("performers") ?: JSONArray()
            val watch = o.optJSONObject("watch")
            return VideoItem(
                id = o.optString("id"),
                title = text(o, "title", "id"),
                creator = text(o, "creator"),
                performers = (0 until perf.length()).map { perf.optString(it) }.filter { it.isNotBlank() },
                duration = text(o, "tech_duration", "duration"),
                resolution = text(o, "tech_resolution", "resolution"),
                thumbVersion = text(o, "thumbnail_updated_at", "thumbVersion"),
                watchPos = watch?.optDouble("pos", 0.0) ?: 0.0,
                watchDur = watch?.optDouble("dur", 0.0) ?: 0.0,
            )
        }
    }
}

data class LibraryPage(val items: List<VideoItem>, val total: Int, val page: Int, val totalPages: Int)

/** The session cookie the server sets at sign-in, kept between app starts. */
class PrefsCookieJar(private val prefs: Prefs) : CookieJar {
    private val cookies = mutableListOf<Cookie>()

    init {
        runCatching {
            val arr = JSONArray(prefs.cookies)
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                val url = o.getString("url").toHttpUrlOrNull() ?: continue
                Cookie.parse(url, o.getString("cookie"))?.let { cookies.add(it) }
            }
        }
    }

    @Synchronized
    override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
        for (c in cookies) {
            this.cookies.removeAll { it.name == c.name && it.domain == c.domain && it.path == c.path }
            if (c.expiresAt > System.currentTimeMillis()) this.cookies.add(c)
        }
        persist(url)
    }

    @Synchronized
    override fun loadForRequest(url: HttpUrl): List<Cookie> {
        val now = System.currentTimeMillis()
        return cookies.filter { it.expiresAt > now && it.matches(url) }
    }

    @Synchronized
    fun clear() {
        cookies.clear()
        prefs.cookies = "[]"
    }

    /** "name=value; ..." for a request made outside OkHttp (the system's download manager). */
    fun header(url: String): String {
        val u = url.toHttpUrlOrNull() ?: return ""
        return loadForRequest(u).joinToString("; ") { "${it.name}=${it.value}" }
    }

    private fun persist(url: HttpUrl) {
        val arr = JSONArray()
        val base = "${url.scheme}://${url.host}:${url.port}/"
        for (c in cookies) arr.put(JSONObject().put("url", base).put("cookie", c.toString()))
        prefs.cookies = arr.toString()
    }
}

/** The PMV Nexus server's API (the same one the web pages use; signed in with the session cookie). */
class Api(private val prefs: Prefs) {
    val cookies = PrefsCookieJar(prefs)
    val client: OkHttpClient = OkHttpClient.Builder()
        .cookieJar(cookies)
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .build()
    private val json = "application/json; charset=utf-8".toMediaType()

    val base: String get() = prefs.server

    fun thumbnailUrl(v: VideoItem): String = "$base/api/library/${v.id}/thumbnail?v=${v.thumbVersion}"
    fun streamUrl(id: String): String = "$base/api/library/$id/stream"

    private fun call(request: Request): JSONObject {
        client.newCall(request).execute().use { r ->
            val text = r.body?.string().orEmpty()
            if (r.code == 401) {
                prefs.signedIn = false
                throw ApiException(detail(text) ?: "Signed out — sign in again", 401)
            }
            if (!r.isSuccessful) throw ApiException(detail(text) ?: "The server answered ${r.code}", r.code)
            return if (text.isBlank()) JSONObject() else JSONObject(text)
        }
    }

    private fun detail(text: String): String? = runCatching { JSONObject(text).optString("detail").takeIf { it.isNotBlank() } }.getOrNull()

    /** Signs in and keeps the session. server: "http://host:port" (normalised by the caller). */
    suspend fun signIn(server: String, username: String, password: String): Unit = withContext(Dispatchers.IO) {
        if (server.toHttpUrlOrNull() == null) throw ApiException("That isn't a server address")
        cookies.clear()
        prefs.server = server
        val body = JSONObject().put("username", username).put("password", password).toString().toRequestBody(json)
        call(Request.Builder().url("$server/api/auth/login").post(body).build())
        prefs.username = username
        prefs.signedIn = true
    }

    suspend fun signOut(): Unit = withContext(Dispatchers.IO) {
        runCatching { call(Request.Builder().url("$base/api/auth/logout").post("{}".toRequestBody(json)).build()) }
        cookies.clear()
        prefs.signedIn = false
    }

    suspend fun library(page: Int, search: String, pageSize: Int = 60): LibraryPage = withContext(Dispatchers.IO) {
        val url = ("$base/api/library").toHttpUrlOrNull()!!.newBuilder()
            .addQueryParameter("page", page.toString())
            .addQueryParameter("page_size", pageSize.toString())
            .addQueryParameter("statuses", "done")
            .addQueryParameter("sort_key", "created_at")
            .addQueryParameter("sort_dir", "desc")
            .apply { if (search.isNotBlank()) addQueryParameter("search", search.trim()) }
            .build()
        val o = call(Request.Builder().url(url).get().build())
        val arr = o.optJSONArray("items") ?: JSONArray()
        LibraryPage(
            items = (0 until arr.length()).map { VideoItem.fromJson(arr.getJSONObject(it)) },
            total = o.optInt("total"), page = o.optInt("page", page), totalPages = o.optInt("total_pages", 1),
        )
    }

    /** Where you are in a video, for the web pages' "continue watching" too. */
    suspend fun savePosition(id: String, positionSec: Double, durationSec: Double): Unit = withContext(Dispatchers.IO) {
        if (durationSec <= 0) return@withContext
        val body = JSONObject().put("position", positionSec.coerceAtLeast(0.0)).put("duration", durationSec).toString().toRequestBody(json)
        call(Request.Builder().url("$base/api/library/$id/position").put(body).build())
    }

    /** BLOCKING: a file from the server (a thumbnail for the offline list). */
    fun fetchBytes(url: String): ByteArray? = runCatching {
        client.newCall(Request.Builder().url(url).get().build()).execute().use { r -> if (r.isSuccessful) r.body?.bytes() else null }
    }.getOrNull()

    companion object {
        /** "192.168.1.5:8676" -> "http://192.168.1.5:8676"; no trailing slash. */
        fun normalise(input: String): String {
            var s = input.trim().trimEnd('/')
            if (s.isNotEmpty() && !s.startsWith("http://", true) && !s.startsWith("https://", true)) s = "http://$s"
            return s
        }
    }
}
