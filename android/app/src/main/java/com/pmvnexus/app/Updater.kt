package com.pmvnexus.app

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageInstaller
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

/** A release of the app on GitHub that has an APK. */
data class AppRelease(val version: String, val name: String, val notes: String, val page: String, val publishedAt: String,
                      val apkUrl: String, val apkName: String, val apkSize: Long, val shaUrl: String?,
                      /** 4.6.0: the APK kept on your server (downloaded from it, signed in; its SHA-256 given here). */
                      val fromServer: Boolean = false, val sha256: String = "")

/**
 * 4.5.0: updates for the app itself. Looks at this project's GitHub releases (published ones only, as the
 * server's own update check: not drafts, pre-releases or test builds) for PMV-Nexus-Android-<version>.apk,
 * downloads it into the app's cache, checks it against the release's .sha256 and its signature against the
 * installed app's, and hands it to Android's installer (PackageInstaller) -- Android asks you to confirm.
 * Which release: the newest, or the one matching your server's version (My Settings -> Updates).
 */
class Updater(private val app: NexusApp) {
    var checking by mutableStateOf(false); private set
    var releases by mutableStateOf<List<AppRelease>>(emptyList()); private set
    /** 4.6.0: the APK kept on your server, and what the server's own update check knows of GitHub. */
    var onServer by mutableStateOf<AppRelease?>(null); private set
    var serverKnowsLatest by mutableStateOf(""); private set
    var serverError by mutableStateOf(""); private set
    var lastError by mutableStateOf(""); private set
    var downloading by mutableStateOf(false); private set
    var progress by mutableFloatStateOf(0f); private set
    var ready by mutableStateOf<File?>(null); private set
    var readyVersion by mutableStateOf(""); private set
    /** What happened last (an install that failed or was cancelled, a check that went wrong). */
    var status by mutableStateOf(""); internal set

    private val client = OkHttpClient.Builder().connectTimeout(20, TimeUnit.SECONDS).readTimeout(60, TimeUnit.SECONDS).build()
    private val folder get() = File(app.cacheDir, "updates").apply { mkdirs() }

    init {   // 4.6.0: a downloaded update that's installed now (or older) isn't kept
        runCatching {
            File(app.cacheDir, "updates").listFiles()?.forEach { f ->
                val v = Regex("PMV-Nexus-Android-([0-9.]+)\\.apk").find(f.name)?.groupValues?.get(1)
                if (f.name.endsWith(".part") || (v != null && compare(v, installed) <= 0)) f.delete()
            }
        }
    }

    val installed: String get() = runCatching { app.packageManager.getPackageInfo(app.packageName, 0).versionName }.getOrNull() ?: "0"

    /** Every APK that may be offered, by "Get updates from": your server's and / or GitHub's, newest first
     *  (your server's first of two of the same version: no internet needed). */
    fun candidates(): List<AppRelease> {
        val local = onServer?.let { listOf(it) }.orEmpty()
        val list = when (app.ui.updateSource) {
            "server" -> local
            "github" -> releases
            else -> local + releases.filter { r -> local.none { it.version == r.version } }
        }
        return list.sortedWith { a, b -> compare(b.version, a.version) }
    }

    /** The release to offer: the newest, or the server's version when that's chosen (and it exists). */
    fun target(): AppRelease? {
        val list = candidates()
        if (app.ui.updateTarget == "server") {
            val sv = app.live.serverVersion ?: return list.firstOrNull()
            return list.firstOrNull { it.version == sv }
        }
        return list.firstOrNull()
    }

    /** An update to offer: the target release when it isn't the installed version and you didn't skip it. */
    fun available(): AppRelease? = target()?.takeIf { compare(it.version, installed) != 0 && (app.ui.updateTarget == "server" || compare(it.version, installed) > 0) }

    fun offered(): AppRelease? = available()?.takeIf { it.version != app.ui.skippedVersion }

    /** Checks when it's time (My Settings -> Updates -> Look for updates). */
    suspend fun checkIfDue() {
        val every = when (app.ui.updateCheck) { "open" -> 0L; "daily" -> 86_400_000L; "weekly" -> 7 * 86_400_000L; else -> return }
        if (System.currentTimeMillis() - app.ui.lastUpdateCheck < every) return
        check()
        if (app.ui.autoDownload && offered() != null && ready == null) runCatching { download() }
    }

    /** 4.6.0: the APK kept on your server (Help -> About on the web), when signed in and reachable. */
    private suspend fun checkServer() {
        if (!app.prefs.signedIn) { onServer = null; return }
        try {
            val d = app.api.get("/api/android/app")
            val a = d.optJSONObject("app")
            onServer = a?.let {
                AppRelease(it.optString("version"), "On your server", "", "", "", app.api.abs(d.optString("download", "/api/android/app.apk")),
                    it.optString("name"), it.optLong("size"), null, fromServer = true, sha256 = it.optString("sha256"))
            }
            serverKnowsLatest = d.optJSONObject("github")?.optString("latest").orEmpty().let { if (it == "null") "" else it }
            serverError = ""
        } catch (e: Exception) {
            serverError = e.message ?: e.javaClass.simpleName
        }
    }

    suspend fun check() {
        if (checking) return
        checking = true
        if (app.ui.updateSource != "github") checkServer()
        if (app.ui.updateSource == "server") {   // your server only: no internet needed
            app.ui.lastUpdateCheck = System.currentTimeMillis()
            lastError = serverError
            checking = false
            return
        }
        try {
            val body = withContext(Dispatchers.IO) {
                client.newCall(Request.Builder().url(RELEASES).header("Accept", "application/vnd.github+json").build()).execute().use { r ->
                    if (r.code == 403 || r.code == 429) throw IllegalStateException("GitHub asks to wait a while (too many checks from this network)")
                    if (!r.isSuccessful) throw IllegalStateException("GitHub answered ${r.code}")
                    r.body?.string() ?: "[]"
                }
            }
            val out = ArrayList<AppRelease>()
            val arr = JSONArray(body)
            for (i in 0 until arr.length()) {
                val r = arr.optJSONObject(i) ?: continue
                val tag = r.optString("tag_name")
                if (r.optBoolean("draft") || r.optBoolean("prerelease") || !TAG.matches(tag)) continue   // as the server's check
                val version = tag.removePrefix("v")
                val assets = r.optJSONArray("assets") ?: JSONArray()
                var apk: org.json.JSONObject? = null
                var sha: String? = null
                for (j in 0 until assets.length()) {
                    val a = assets.optJSONObject(j) ?: continue
                    val n = a.optString("name")
                    if (n.startsWith("PMV-Nexus-Android-") && n.endsWith(".apk")) apk = a
                    else if (n.startsWith("PMV-Nexus-Android-") && n.endsWith(".apk.sha256")) sha = a.optString("browser_download_url")
                }
                apk ?: continue
                out += AppRelease(version, r.optString("name").ifEmpty { "v$version" }, r.optString("body"), r.optString("html_url"),
                    r.optString("published_at"), apk.optString("browser_download_url"), apk.optString("name"), apk.optLong("size"), sha)
            }
            releases = out.sortedWith { a, b -> compare(b.version, a.version) }
            app.ui.lastUpdateCheck = System.currentTimeMillis()
            lastError = ""
        } catch (e: Exception) {
            // no internet is fine when your server has the app
            lastError = if (onServer != null) "" else e.message ?: e.javaClass.simpleName
            if (onServer != null) app.ui.lastUpdateCheck = System.currentTimeMillis()
        } finally {
            checking = false
        }
    }

    /** Downloads the target release's APK (checked against its .sha256) into the app's cache. */
    suspend fun download(release: AppRelease? = available()) {
        val rel = release ?: return
        if (downloading) return
        downloading = true
        progress = 0f
        status = ""
        try {
            val file = withContext(Dispatchers.IO) {
                folder.listFiles()?.forEach { it.delete() }   // earlier downloads
                val part = File(folder, rel.apkName + ".part")
                val http = if (rel.fromServer) app.api.streamClient else client   // your server: signed in
                http.newCall(Request.Builder().url(rel.apkUrl).build()).execute().use { r ->
                    if (!r.isSuccessful) throw IllegalStateException("The download failed (${r.code})")
                    val body = r.body ?: throw IllegalStateException("The download was empty")
                    val total = body.contentLength().takeIf { it > 0 } ?: rel.apkSize
                    val digest = MessageDigest.getInstance("SHA-256")
                    body.byteStream().use { input ->
                        part.outputStream().use { out ->
                            val buf = ByteArray(64 * 1024)
                            var done = 0L
                            while (true) {
                                val n = input.read(buf)
                                if (n < 0) break
                                out.write(buf, 0, n)
                                digest.update(buf, 0, n)
                                done += n
                                if (total > 0) progress = (done.toFloat() / total).coerceIn(0f, 1f)
                            }
                        }
                    }
                    val hash = digest.digest().joinToString("") { "%02x".format(it) }
                    if (rel.sha256.length == 64 && rel.sha256.lowercase() != hash) { part.delete(); throw IllegalStateException("The download doesn't match the server's SHA-256: not installed") }
                    rel.shaUrl?.let { url ->
                        val want = client.newCall(Request.Builder().url(url).build()).execute().use { s -> s.body?.string().orEmpty() }
                            .trim().split(Regex("\\s+")).firstOrNull()?.lowercase().orEmpty()
                        if (want.length == 64 && want != hash) { part.delete(); throw IllegalStateException("The download doesn't match the release's SHA-256: not installed") }
                    }
                }
                File(folder, rel.apkName).also { part.renameTo(it) }
            }
            ready = file
            readyVersion = rel.version
        } catch (e: Exception) {
            status = e.message ?: e.javaClass.simpleName
            throw e
        } finally {
            downloading = false
        }
    }

    /** May this app hand APKs to the installer (Settings -> Install unknown apps)? */
    fun mayInstall(): Boolean = Build.VERSION.SDK_INT < Build.VERSION_CODES.O || app.packageManager.canRequestPackageInstalls()

    fun openInstallSetting(context: Context) {
        context.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${app.packageName}")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    /** Whether the downloaded APK is signed like this app (else Android refuses to install it over this one). */
    fun sameSignature(file: File): Boolean? = runCatching {
        val pm = app.packageManager
        val flags = if (Build.VERSION.SDK_INT >= 28) PackageManager.GET_SIGNING_CERTIFICATES else @Suppress("DEPRECATION") PackageManager.GET_SIGNATURES
        fun certs(p: PackageInfo?): Set<String>? = p?.let {
            if (Build.VERSION.SDK_INT >= 28) it.signingInfo?.apkContentsSigners?.map { s -> s.toCharsString() }?.toSet()
            else @Suppress("DEPRECATION") it.signatures?.map { s -> s.toCharsString() }?.toSet()
        }
        val mine = certs(pm.getPackageInfo(app.packageName, flags))
        val theirs = certs(pm.getPackageArchiveInfo(file.absolutePath, flags))
        if (mine == null || theirs == null) null else mine == theirs
    }.getOrNull()

    /** Hands the downloaded APK to Android's installer; Android shows its own "Update this app?". */
    suspend fun install(context: Context) {
        val file = ready ?: return
        status = ""
        withContext(Dispatchers.IO) {
            val installer = app.packageManager.packageInstaller
            val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply {
                setAppPackageName(app.packageName)
                if (Build.VERSION.SDK_INT >= 31) setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
            }
            val id = installer.createSession(params)
            installer.openSession(id).use { s ->
                file.inputStream().use { input -> s.openWrite("app.apk", 0, file.length()).use { out -> input.copyTo(out); s.fsync(out) } }
                val intent = Intent(context, InstallResult::class.java).setPackage(app.packageName)
                val flags = PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
                s.commit(PendingIntent.getBroadcast(context, id, intent, flags).intentSender)
            }
        }
        status = "Installing… Android asks you to confirm."
    }

    fun forget() {
        folder.listFiles()?.forEach { it.delete() }
        ready = null
        readyVersion = ""
    }

    companion object {
        const val REPO = "edstagdh/PMV_Nexus"   // the server's own (backend/app_info.py)
        const val RELEASES = "https://api.github.com/repos/$REPO/releases?per_page=30"
        const val RELEASES_PAGE = "https://github.com/$REPO/releases"
        private val TAG = Regex("^v?\\d+\\.\\d+(\\.\\d+)?$")

        /** 4.10.0 > 4.9.2: compares numbered parts. */
        fun compare(a: String, b: String): Int {
            val x = a.split('.', '-').map { it.takeWhile(Char::isDigit).toIntOrNull() ?: 0 }
            val y = b.split('.', '-').map { it.takeWhile(Char::isDigit).toIntOrNull() ?: 0 }
            for (i in 0 until maxOf(x.size, y.size)) {
                val d = (x.getOrElse(i) { 0 }).compareTo(y.getOrElse(i) { 0 })
                if (d != 0) return d
            }
            return 0
        }
    }
}

/** What Android's installer says about the update: asks you to confirm, or why it didn't install. */
class InstallResult : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = context.applicationContext as NexusApp
        when (val code = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION")
                val confirm = if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java) else intent.getParcelableExtra(Intent.EXTRA_INTENT)
                confirm?.let { context.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
            }
            PackageInstaller.STATUS_SUCCESS -> app.updater.status = "Updated."
            PackageInstaller.STATUS_FAILURE_ABORTED -> app.updater.status = "The update was cancelled."
            PackageInstaller.STATUS_FAILURE_CONFLICT, PackageInstaller.STATUS_FAILURE_INCOMPATIBLE ->
                app.updater.status = "Android refused it: the new version is signed with a different key (a test build?). Remove the app first, then install it from the release page (its downloads go with it)."
            PackageInstaller.STATUS_FAILURE_STORAGE -> app.updater.status = "Not enough room on this device."
            else -> app.updater.status = "It didn't install (${intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: code})."
        }
    }
}
