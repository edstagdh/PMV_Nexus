package com.pmvnexus.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import org.json.JSONArray
import org.json.JSONObject

/**
 * 4.4.0: any answer of the server shown readably (status panels, Monitoring, Stats, Tools): names
 * made readable, sizes and times formatted, lists of numbers drawn as bars, nested parts indented.
 */
private val TIME_KEY = Regex("(_at|_ts|^at|time|since|until|started|finished)$")
private val BYTE_KEY = Regex("(bytes|_size|size_b|_free$|_used$|_total$)")

fun readableKey(k: String): String = k.replace('_', ' ').replace(Regex("([a-z])([A-Z])"), "$1 $2").replaceFirstChar { it.uppercase() }

fun readableValue(k: String, v: Any?): String = when (v) {
    null, JSONObject.NULL -> "—"
    is Boolean -> if (v) "Yes" else "No"
    is Number -> {
        val d = v.toDouble()
        when {
            TIME_KEY.containsMatchIn(k) && d > 1_000_000_000 && d < 10_000_000_000 -> Fmt.dateTime(d)
            BYTE_KEY.containsMatchIn(k) && d > 1024 -> Fmt.bytes(d)
            k.endsWith("_mb") -> Fmt.bytes(d * 1024 * 1024)
            k.contains("percent") || k.endsWith("_pct") -> "${"%.1f".format(d).removeSuffix(".0")} %"
            k.endsWith("seconds") || k == "uptime" -> Fmt.uptime(d)
            d % 1.0 == 0.0 -> Fmt.number(d)
            else -> "%.2f".format(d)
        }
    }
    else -> v.toString()
}

@Composable
fun JsonView(value: Any?, depth: Int = 0, skip: Set<String> = emptySet(), maxItems: Int = 30) {
    when (value) {
        is JSONObject -> Column(Modifier.padding(start = if (depth > 0) 10.dp else 0.dp)) {
            value.keys().asSequence().filter { it !in skip }.forEach { k ->
                when (val v = value.opt(k)) {
                    is JSONObject -> { Text(readableKey(k), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(top = 6.dp)); JsonView(v, depth + 1, maxItems = maxItems) }
                    is JSONArray -> {
                        Text(readableKey(k) + " (${v.length()})", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(top = 6.dp))
                        JsonView(v, depth + 1, maxItems = maxItems)
                    }
                    else -> InfoRow(readableKey(k), readableValue(k, v))
                }
            }
        }
        is JSONArray -> {
            val n = value.length()
            val allNumbers = n > 1 && (0 until n).all { value.opt(it) is Number }
            val series = n > 1 && (0 until n).all { i -> value.optJSONObject(i)?.let { o -> o.keys().asSequence().count { o.opt(it) is Number } >= 1 } == true }
            when {
                n == 0 -> Hint("None")
                allNumbers -> Bars((0 until n).map { value.optDouble(it) }, (0 until n).map { "" })
                series && n <= 400 && depth > 0 -> SeriesView(value)
                else -> {
                    var all by remember { mutableStateOf(false) }
                    Column(Modifier.padding(start = 10.dp)) {
                        (0 until (if (all) n else minOf(n, maxItems))).forEach { i ->
                            when (val v = value.opt(i)) {
                                is JSONObject -> Panel(modifier = Modifier.padding(vertical = 3.dp)) { JsonView(v, depth + 1, maxItems = maxItems) }
                                else -> Text("• " + readableValue("", v), style = MaterialTheme.typography.bodySmall)
                            }
                        }
                        if (n > maxItems) TextButton(onClick = { all = !all }) { Text(if (all) "Show fewer" else "Show all $n") }
                    }
                }
            }
        }
        else -> Text(readableValue("", value), style = MaterialTheme.typography.bodySmall)
    }
}

/** A list of {label, number...} as bars of its first number (by day, by name...). */
@Composable
private fun SeriesView(arr: JSONArray) {
    val rows = (0 until arr.length()).mapNotNull { arr.optJSONObject(it) }
    val first = rows.first()
    val labelKey = first.keys().asSequence().firstOrNull { first.opt(it) is String }
    val numKeys = first.keys().asSequence().filter { first.opt(it) is Number }.toList()
    var key by remember { mutableStateOf(numKeys.first()) }
    if (numKeys.size > 1) Chips(Modifier.padding(vertical = 4.dp)) { numKeys.forEach { k -> Chip(readableKey(k), selected = k == key, color = MaterialTheme.colorScheme.primary) { key = k } } }
    Bars(rows.map { it.optDouble(key, 0.0) }, rows.map { if (labelKey != null) it.optString(labelKey) else "" }, key)
}

@Composable
fun Bars(values: List<Double>, labels: List<String>, key: String = "") {
    val max = values.maxOrNull()?.takeIf { it > 0 } ?: 1.0
    if (values.size > 40 && labels.all { it.length >= 8 }) {
        // a long time series: one thin bar each, first and last label under it
        Row(Modifier.fillMaxWidth().height(90.dp).padding(vertical = 4.dp), verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(1.dp)) {
            values.forEach { v -> Box(Modifier.weight(1f).fillMaxHeight((v / max).toFloat().coerceIn(0.01f, 1f)).background(MaterialTheme.colorScheme.primary)) }
        }
        Row(Modifier.fillMaxWidth()) {
            Text(labels.first(), style = MaterialTheme.typography.labelSmall, modifier = Modifier.weight(1f))
            Text(labels.last(), style = MaterialTheme.typography.labelSmall)
        }
        return
    }
    Column(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        values.zip(labels).take(60).forEach { (v, l) ->
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 1.dp)) {
                Text(l, style = MaterialTheme.typography.labelSmall, maxLines = 1, modifier = Modifier.weight(0.38f))
                Box(Modifier.weight(0.5f).height(10.dp)) {
                    Box(Modifier.fillMaxWidth((v / max).toFloat().coerceIn(0.005f, 1f)).fillMaxHeight().clip(MaterialTheme.shapes.extraSmall).background(MaterialTheme.colorScheme.primary))
                }
                Text(readableValue(key, v), style = MaterialTheme.typography.labelSmall, modifier = Modifier.weight(0.22f).padding(start = 6.dp))
            }
        }
    }
}
