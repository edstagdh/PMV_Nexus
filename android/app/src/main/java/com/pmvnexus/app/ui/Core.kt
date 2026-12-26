package com.pmvnexus.app.ui

import android.content.Context
import android.widget.Toast
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import com.pmvnexus.app.ApiException
import com.pmvnexus.app.NexusApp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.text.DateFormat
import java.text.NumberFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToLong

// ------------------------------------------------------------------ navigation
/**
 * 4.4.0: one entry of the back stack. What a page loads is kept with its entry (store), so going
 * back shows it as it was -- data, place in the list -- until the entry is left for good.
 */
class NavEntry(val route: Route, val id: Long) {
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    val store = HashMap<String, Any?>()
    fun close() = scope.cancel()
}

class Nav(start: Route) {
    private var next = 1L
    val stack = mutableStateListOf(NavEntry(start, 0))
    val top: NavEntry get() = stack.last()

    fun go(route: Route) {
        if (top.route == route) return
        stack.add(NavEntry(route, next++))
    }

    /** -> false when there's nothing to go back to. */
    fun back(): Boolean {
        if (stack.size <= 1) return false
        stack.removeAt(stack.lastIndex).close()
        return true
    }

    /** A place from the menu: starts a new history from there (keeps a page already open as the root). */
    fun root(route: Route) {
        while (stack.size > 1) stack.removeAt(stack.lastIndex).close()
        if (stack[0].route != route) {
            stack[0].close()
            stack[0] = NavEntry(route, next++)
        }
    }

    /** Replaces the page shown (e.g. the next video) without a new history step. */
    fun replace(route: Route) {
        val old = stack.removeAt(stack.lastIndex)
        old.close()
        stack.add(NavEntry(route, next++))
    }
}

val LocalApp = staticCompositionLocalOf<NexusApp> { error("no app") }
val LocalNav = staticCompositionLocalOf<Nav> { error("no nav") }
val LocalEntry = staticCompositionLocalOf<NavEntry> { error("no entry") }

/** A value kept with the current page's entry (survives going to another page and back). */
@Composable
@Suppress("UNCHECKED_CAST")
fun <T> keep(key: String, init: () -> T): T {
    val entry = LocalEntry.current
    return remember(entry, key) { entry.store.getOrPut(key) { init() } as T }
}

/** A value kept with the entry that can change (a page's choices: search text, filters, tab...). */
@Composable
fun <T> keepState(key: String, init: () -> T): androidx.compose.runtime.MutableState<T> = keep(key) { mutableStateOf(init()) }

// ------------------------------------------------------------------ loading
class LoadState<T>(private val scope: CoroutineScope) {
    var data by mutableStateOf<T?>(null)
    var error by mutableStateOf("")
    var loading by mutableStateOf(false)
    internal var block: (suspend () -> T)? = null
    internal var deps: List<Any?>? = null
    private var job: Job? = null

    /** Loads again; quiet: without the spinner (a live update). */
    fun reload(quiet: Boolean = false) {
        val b = block ?: return
        job?.cancel()
        job = scope.launch {
            if (!quiet || data == null) loading = true
            try {
                data = b()
                error = ""
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (!quiet || data == null) error = errorText(e)
            } finally {
                loading = false
            }
        }
    }
}

/** Loads with the page's entry: again when deps change (not when you come back to the page). */
@Composable
@Suppress("UNCHECKED_CAST")
fun <T> rememberLoad(key: String, vararg deps: Any?, block: suspend () -> T): LoadState<T> {
    val entry = LocalEntry.current
    val latest = rememberUpdatedState(block)
    val st = remember(entry, key) { entry.store.getOrPut("load:$key") { LoadState<T>(entry.scope) } as LoadState<T> }
    st.block = { latest.value() }
    val d = deps.toList()
    LaunchedEffect(st, d) {
        if (st.deps != d || (st.data == null && !st.loading && st.error.isEmpty())) {
            st.deps = d
            st.reload()
        }
    }
    return st
}

/** Runs action when the live updates say something changed that match() cares about (at most every 0.7 s). */
@Composable
fun OnLive(match: (List<String>?) -> Boolean = { true }, action: () -> Unit) {
    val app = LocalApp.current
    val m = rememberUpdatedState(match)
    val a = rememberUpdatedState(action)
    LaunchedEffect(Unit) {
        var last = 0L
        var pending: Job? = null
        app.live.changes.collect { changed ->
            if (!m.value(changed)) return@collect
            val now = System.currentTimeMillis()
            if (now - last > 700) { last = now; a.value() }
            else if (pending?.isActive != true) pending = launch { delay(700); last = System.currentTimeMillis(); a.value() }
        }
    }
}

/** Runs work in the page's scope, showing what went wrong as a toast. */
fun NavEntry.task(context: Context, ok: String? = null, work: suspend () -> Unit) {
    scope.launch {
        try {
            work()
            if (ok != null) context.toast(ok)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            context.toast(errorText(e), long = true)
        }
    }
}

fun errorText(e: Throwable): String = when (e) {
    is ApiException -> e.message ?: "The server said no"
    is java.net.ConnectException, is java.net.UnknownHostException -> "Can't reach the server"
    is java.net.SocketTimeoutException -> "The server took too long to answer"
    else -> e.message ?: e.javaClass.simpleName
}

fun Context.toast(text: String, long: Boolean = false) {
    if (text.isNotBlank()) Toast.makeText(this, text, if (long) Toast.LENGTH_LONG else Toast.LENGTH_SHORT).show()
}

// ------------------------------------------------------------------ formatting
object Fmt {
    /** "3:07" / "1:02:07". */
    fun duration(seconds: Double?): String {
        if (seconds == null || seconds.isNaN()) return ""
        val s = seconds.roundToLong()
        val h = s / 3600
        val m = (s % 3600) / 60
        val sec = s % 60
        return if (h > 0) "%d:%02d:%02d".format(h, m, sec) else "%d:%02d".format(m, sec)
    }

    /** "00:03:07" / "3:07" text -> seconds. */
    fun parseDuration(text: String?): Double? {
        if (text.isNullOrBlank()) return null
        val parts = text.trim().split(":").map { it.toDoubleOrNull() ?: return null }
        return parts.fold(0.0) { acc, n -> acc * 60 + n }
    }

    /** "00:03:07" -> "3:07" (the server's tech_duration). */
    fun shortDuration(text: String?): String = parseDuration(text)?.let { duration(it) } ?: (text ?: "")

    fun bytes(n: Double?): String {
        if (n == null || n < 0) return "—"
        if (n < 1024) return "${n.toLong()} B"
        val units = listOf("KB", "MB", "GB", "TB")
        var v = n / 1024
        var i = 0
        while (v >= 1024 && i < units.size - 1) { v /= 1024; i++ }
        return if (v < 10) "%.1f %s".format(v, units[i]) else "%.0f %s".format(v, units[i])
    }

    fun compact(n: Double?): String {
        if (n == null) return ""
        val a = abs(n)
        return when {
            a >= 1e9 -> trim(n / 1e9) + "B"
            a >= 1e6 -> trim(n / 1e6) + "M"
            a >= 1e3 -> trim(n / 1e3) + "K"
            else -> NumberFormat.getIntegerInstance().format(n.roundToLong())
        }
    }

    private fun trim(v: Double): String = if (abs(v) >= 100) "%.0f".format(v) else "%.1f".format(v).removeSuffix(".0").removeSuffix(",0")

    fun number(n: Double?): String = if (n == null) "" else NumberFormat.getInstance().format(n)

    /** Unix seconds -> a short local date and time. */
    fun dateTime(seconds: Double?): String {
        if (seconds == null || seconds <= 0) return "—"
        return DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT).format(Date((seconds * 1000).toLong()))
    }

    fun date(seconds: Double?): String {
        if (seconds == null || seconds <= 0) return "—"
        return DateFormat.getDateInstance(DateFormat.MEDIUM).format(Date((seconds * 1000).toLong()))
    }

    /** ISO text ("2026-12-26" / "2026-12-26T10:00:00Z") -> seconds. */
    fun iso(text: String?): Double? {
        if (text.isNullOrBlank()) return null
        return runCatching { java.time.OffsetDateTime.parse(text).toEpochSecond().toDouble() }.getOrNull()
            ?: runCatching { java.time.LocalDateTime.parse(text.removeSuffix("Z")).atZone(java.time.ZoneId.systemDefault()).toEpochSecond().toDouble() }.getOrNull()
            ?: runCatching { java.time.LocalDate.parse(text.take(10)).atStartOfDay(java.time.ZoneId.systemDefault()).toEpochSecond().toDouble() }.getOrNull()
    }

    /** "5 min ago" / "3 h ago" / "2 days ago" / a date. */
    fun ago(seconds: Double?): String {
        if (seconds == null || seconds <= 0) return ""
        val d = System.currentTimeMillis() / 1000.0 - seconds
        return when {
            d < 60 -> "just now"
            d < 3600 -> "${(d / 60).toInt()} min ago"
            d < 86400 -> "${(d / 3600).toInt()} h ago"
            d < 86400 * 14 -> "${(d / 86400).toInt()} days ago"
            else -> date(seconds)
        }
    }

    /** "1920x1080" -> "FHD" (the web's buckets). */
    fun quality(resolution: String?): String {
        val m = Regex("(\\d+)\\s*[x×]\\s*(\\d+)", RegexOption.IGNORE_CASE).find(resolution ?: "") ?: return resolution ?: ""
        val w = m.groupValues[1].toInt()
        val h = m.groupValues[2].toInt()
        val side = minOf(w, h)
        return listOf(3240 to "8K", 1800 to "UHD", 1260 to "QHD", 900 to "FHD", 600 to "HD", 420 to "SD", 0 to "LD").first { side >= it.first }.second
    }

    fun codec(codec: String?): String {
        val c = codec ?: return ""
        return when {
            Regex("av0?1", RegexOption.IGNORE_CASE).containsMatchIn(c) -> "AV1"
            Regex("hevc|h\\.?265|x265", RegexOption.IGNORE_CASE).containsMatchIn(c) -> "HEVC"
            Regex("avc|h\\.?264|x264", RegexOption.IGNORE_CASE).containsMatchIn(c) -> "AVC"
            else -> c
        }
    }

    /** "92%" / "92.4" -> 92.4 */
    fun rating(text: String?): Double? = text?.replace("%", "")?.trim()?.toDoubleOrNull()

    fun uptime(seconds: Double?): String {
        val s = (seconds ?: 0.0).toLong().coerceAtLeast(0)
        val d = s / 86400
        val h = (s % 86400) / 3600
        val m = (s % 3600) / 60
        return when { d > 0 -> "${d}d ${h}h"; h > 0 -> "${h}h ${m}m"; else -> "${m}m" }
    }

    /** "Alpha vs beta" -> "Alpha Vs Beta" (how the app shows tags and performers). */
    fun capWords(v: String): String = v.split(" ").joinToString(" ") { w -> w.replaceFirstChar { if (it.isLowerCase()) it.titlecase(Locale.getDefault()) else it.toString() } }
}
