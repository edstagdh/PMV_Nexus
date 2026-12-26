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

/**
 * The PMV Nexus server's API (the same one the web pages use; signed in with the session cookie).
 * 4.4.0: generic calls for every page -- get / post / put / patch / delete answer the server's JSON
 * (a JSONObject, or a JSONArray for the few list answers) -- plus a streamed file upload.
 */
class Api(private val prefs: Prefs) {
    val cookies = PrefsCookieJar(prefs)
    val client: OkHttpClient = OkHttpClient.Builder()
        .cookieJar(cookies)
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .build()
    /** For the live updates (a stream that stays open). */
    val streamClient: OkHttpClient = client.newBuilder().readTimeout(0, TimeUnit.SECONDS).build()
    /** For uploads (a big file can take long). */
    private val uploadClient: OkHttpClient = client.newBuilder().writeTimeout(0, TimeUnit.SECONDS).readTimeout(30, TimeUnit.MINUTES).build()
    private val json = "application/json; charset=utf-8".toMediaType()

    val base: String get() = prefs.server

    fun thumbnailUrl(v: VideoItem): String = "$base/api/library/${v.id}/thumbnail?v=${v.thumbVersion}"
    fun streamUrl(id: String): String = "$base/api/library/${enc(id)}/stream"
    /** 4.5.0: width > 0 = a small copy at least that wide (walls of many pictures). */
    fun thumb(id: String, version: String = "", width: Int = 0): String =
        "$base/api/library/${enc(id)}/thumbnail" + listOfNotNull(version.takeIf { it.isNotEmpty() }?.let { "v=$it" }, width.takeIf { it > 0 }?.let { "w=$it" })
            .joinToString("&").let { if (it.isEmpty()) "" else "?$it" }
    fun preview(id: String, version: String = ""): String = "$base/api/library/${enc(id)}/preview" + if (version.isNotEmpty()) "?v=$version" else ""
    /** A path the server gave ("/api/...") or a full address, as a full address. */
    fun abs(pathOrUrl: String): String = when {
        pathOrUrl.isEmpty() -> ""
        pathOrUrl.startsWith("http://") || pathOrUrl.startsWith("https://") -> pathOrUrl
        pathOrUrl.startsWith("/") -> base + pathOrUrl
        else -> "$base/$pathOrUrl"
    }

    /** The full address of a path with its query; a list value is sent once per item, null is left out. */
    fun url(path: String, query: List<Pair<String, Any?>> = emptyList()): String {
        val b = (base + path).toHttpUrlOrNull()?.newBuilder() ?: throw ApiException("That isn't a server address")
        for ((k, v) in query) {
            when (v) {
                null -> {}
                is Iterable<*> -> v.forEach { x -> if (x != null) b.addQueryParameter(k, x.toString()) }
                is Boolean -> b.addQueryParameter(k, if (v) "true" else "false")
                else -> b.addQueryParameter(k, v.toString())
            }
        }
        return b.build().toString()
    }

    private fun call(request: Request): Any {
        client.newCall(request).execute().use { r ->
            val text = r.body?.string().orEmpty()
            if (r.code == 401) {
                prefs.signedIn = false
                throw ApiException(detail(text) ?: "Signed out — sign in again", 401)
            }
            if (!r.isSuccessful) throw ApiException(detail(text) ?: "The server answered ${r.code}", r.code)
            val t = text.trim()
            return when {
                t.isEmpty() -> JSONObject()
                t.startsWith("[") -> JSONArray(t)
                t.startsWith("{") -> JSONObject(t)
                else -> JSONObject().put("text", t)
            }
        }
    }

    private fun detail(text: String): String? = runCatching {
        when (val d = JSONObject(text).opt("detail")) {
            is String -> d.takeIf { it.isNotBlank() }
            is JSONArray -> d.optJSONObject(0)?.optString("msg")?.takeIf { it.isNotBlank() }
            is JSONObject -> d.optString("message").takeIf { it.isNotBlank() } ?: d.toString()
            else -> null
        }
    }.getOrNull()

    private fun body(value: Any?): okhttp3.RequestBody = when (value) {
        null -> "{}".toRequestBody(json)
        is JSONObject, is JSONArray -> value.toString().toRequestBody(json)
        else -> toJson(value).toString().toRequestBody(json)
    }

    suspend fun request(method: String, path: String, payload: Any? = null, query: List<Pair<String, Any?>> = emptyList()): Any =
        withContext(Dispatchers.IO) {
            val b = Request.Builder().url(url(path, query))
            when (method) {
                "GET" -> b.get()
                "DELETE" -> if (payload == null) b.delete() else b.delete(body(payload))
                else -> b.method(method, body(payload))
            }
            call(b.build())
        }

    suspend fun get(path: String, vararg query: Pair<String, Any?>): JSONObject = request("GET", path, null, query.toList()) as? JSONObject ?: JSONObject()
    suspend fun getQ(path: String, query: List<Pair<String, Any?>>): JSONObject = request("GET", path, null, query) as? JSONObject ?: JSONObject()
    suspend fun getArray(path: String, vararg query: Pair<String, Any?>): JSONArray = when (val r = request("GET", path, null, query.toList())) {
        is JSONArray -> r
        is JSONObject -> r.optJSONArray("items") ?: JSONArray()
        else -> JSONArray()
    }
    suspend fun post(path: String, payload: Any? = null, vararg query: Pair<String, Any?>): JSONObject = request("POST", path, payload ?: JSONObject(), query.toList()) as? JSONObject ?: JSONObject()
    suspend fun put(path: String, payload: Any? = null): JSONObject = request("PUT", path, payload ?: JSONObject()) as? JSONObject ?: JSONObject()
    suspend fun patch(path: String, payload: Any? = null): JSONObject = request("PATCH", path, payload ?: JSONObject()) as? JSONObject ?: JSONObject()
    suspend fun delete(path: String, payload: Any? = null, vararg query: Pair<String, Any?>): JSONObject = request("DELETE", path, payload, query.toList()) as? JSONObject ?: JSONObject()

    /** Sends a file (from the phone's storage) as the raw body of a PUT, reporting how much went. */
    suspend fun upload(path: String, resolver: android.content.ContentResolver, uri: android.net.Uri, size: Long,
                       onProgress: (Long) -> Unit): JSONObject = withContext(Dispatchers.IO) {
        val body = object : okhttp3.RequestBody() {
            override fun contentType() = "application/octet-stream".toMediaType()
            override fun contentLength() = if (size > 0) size else -1L
            override fun writeTo(sink: okio.BufferedSink) {
                val input = resolver.openInputStream(uri) ?: throw java.io.IOException("Can't read the file")
                input.use { s ->
                    val buf = ByteArray(256 * 1024)
                    var sent = 0L
                    var last = 0L
                    while (true) {
                        val n = s.read(buf)
                        if (n < 0) break
                        sink.write(buf, 0, n)
                        sent += n
                        if (sent - last >= 1_000_000) { last = sent; onProgress(sent) }
                    }
                    onProgress(sent)
                }
            }
        }
        val req = Request.Builder().url(url(path)).put(body).build()
        uploadClient.newCall(req).execute().use { r ->
            val text = r.body?.string().orEmpty()
            if (!r.isSuccessful) throw ApiException(detail(text) ?: "The server answered ${r.code}", r.code)
            if (text.isBlank()) JSONObject() else runCatching { JSONObject(text) }.getOrDefault(JSONObject())
        }
    }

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

    /** Where you are in a video, for the web pages' "continue watching" too. */
    suspend fun savePosition(id: String, positionSec: Double, durationSec: Double): Unit = withContext(Dispatchers.IO) {
        if (durationSec <= 0) return@withContext
        val body = JSONObject().put("position", positionSec.coerceAtLeast(0.0)).put("duration", durationSec).toString().toRequestBody(json)
        call(Request.Builder().url("$base/api/library/${enc(id)}/position").put(body).build())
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

        /** A path segment (a video id, a name) made safe for an address. */
        fun enc(segment: String): String = java.net.URLEncoder.encode(segment, "UTF-8").replace("+", "%20")
    }
}
