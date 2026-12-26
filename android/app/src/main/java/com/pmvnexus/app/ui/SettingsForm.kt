package com.pmvnexus.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.copy
import com.pmvnexus.app.ja
import com.pmvnexus.app.strs
import org.json.JSONArray
import org.json.JSONObject

/**
 * 4.4.0: a server setting on the form. key may be a path ("contribute.enabled"). The section
 * is sent back whole (what the server gave, with your changes), so nothing you didn't touch moves.
 */
sealed class F(val key: String, val label: String, val hint: String) {
    class Bool(key: String, label: String, hint: String = "") : F(key, label, hint)
    class Num(key: String, label: String, hint: String = "", val min: Double = Double.NEGATIVE_INFINITY, val max: Double = Double.POSITIVE_INFINITY,
              val decimals: Boolean = false, val unit: String = "") : F(key, label, hint)
    class Text(key: String, label: String, hint: String = "", val secret: Boolean = false, val multiline: Boolean = false) : F(key, label, hint)
    class Choice(key: String, label: String, val options: List<Pair<String, String>>, hint: String = "", val number: Boolean = false) : F(key, label, hint)
    class Names(key: String, label: String, hint: String = "", val suggestions: List<String> = emptyList()) : F(key, label, hint)
    class Picks(key: String, label: String, val options: List<Pair<String, String>>, hint: String = "", val ordered: Boolean = false) : F(key, label, hint)
    class Info(key: String, label: String, hint: String = "") : F(key, label, hint)
    class Title(label: String, hint: String = "") : F("", label, hint)
}

fun JSONObject.getPath(path: String): Any? {
    var o: Any? = this
    for (p in path.split(".")) o = (o as? JSONObject)?.opt(p) ?: return null
    return if (o == JSONObject.NULL) null else o
}

fun JSONObject.withPath(path: String, value: Any?): JSONObject {
    val out = copy()
    val parts = path.split(".")
    var o = out
    for (p in parts.dropLast(1)) { o = o.optJSONObject(p) ?: JSONObject().also { n -> o.put(p, n) } }
    o.put(parts.last(), value ?: JSONObject.NULL)
    return out
}

private fun humanize(key: String): String = key.replace('_', ' ').replaceFirstChar { it.uppercase() }

/**
 * A section of server settings: the fields, Save (POST endpoint with the whole section).
 * others: also show the keys of the section the form doesn't know (a newer server), plainly.
 */
@Composable
fun SettingsSection(title: String, data: JSONObject, endpoint: String, fields: List<F>, subtitle: String = "",
                    hidden: Set<String> = emptySet(), others: Boolean = true, method: String = "POST",
                    body: (JSONObject) -> Any = { it }, onSaved: () -> Unit = {}) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var draft by remember(data) { mutableStateOf(data.copy()) }
    val dirty = draft.toString() != data.toString()
    Panel(title, subtitle = subtitle) {
        Column {
            fields.forEach { f -> FieldView(f, draft) { draft = draft.withPath(f.key, it) } }
            if (others) {
                val known = fields.map { it.key.substringBefore(".") }.toSet() + hidden
                draft.keys().asSequence().filter { it !in known }.toList().forEach { k ->
                    when (val v = draft.opt(k)) {
                        is Boolean -> SwitchRow(humanize(k), v) { draft = draft.withPath(k, it) }
                        is Int, is Long -> NumberRow(humanize(k), (v as Number).toDouble()) { draft = draft.withPath(k, it.toLong()) }
                        is Double -> NumberRow(humanize(k), v, decimals = true) { draft = draft.withPath(k, it) }
                        is String -> TextRow(humanize(k), v) { draft = draft.withPath(k, it) }
                        else -> {}
                    }
                }
            }
            Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                PrimaryButton("Save", enabled = dirty) {
                    entry.task(context, "Saved") {
                        app.api.request(method, endpoint, body(draft))
                        onSaved()
                    }
                }
                if (dirty) GhostButton("Undo") { draft = data.copy() }
            }
        }
    }
}

@Composable
fun FieldView(f: F, draft: JSONObject, set: (Any?) -> Unit) {
    val v = if (f.key.isEmpty()) null else draft.getPath(f.key)
    when (f) {
        is F.Title -> { SectionTitle(f.label); Hint(f.hint) }
        is F.Bool -> SwitchRow(f.label, v as? Boolean ?: false, hint = f.hint) { set(it) }
        is F.Num -> {
            val n = (v as? Number)?.toDouble() ?: 0.0
            NumberRow(f.label + if (f.unit.isNotEmpty()) " (${f.unit})" else "", n, hint = f.hint, decimals = f.decimals) {
                val c = it.coerceIn(f.min, f.max)
                set(if (f.decimals) c else c.toLong())
            }
        }
        is F.Text -> TextRow(f.label, (v as? String) ?: "", hint = f.hint, secret = f.secret, multiline = f.multiline) { set(it) }
        is F.Choice -> ChoiceRow(f.label, v?.toString() ?: "", f.options, hint = f.hint) { set(if (f.number) (it.toLongOrNull() ?: it) else it) }
        is F.Names -> {
            val list = (v as? JSONArray)?.strs().orEmpty()
            NamesEditor(f.label, list, f.suggestions) { set(ja(it)) }
            Hint(f.hint)
        }
        is F.Picks -> {
            var open by remember { mutableStateOf(false) }
            val list = (v as? JSONArray)?.strs().orEmpty()
            ChoiceLikeRow(f.label, list.mapNotNull { k -> f.options.firstOrNull { it.first == k }?.second }.joinToString(", ").ifEmpty { "None" }) { open = true }
            Hint(f.hint)
            if (open) OrderPickDialog(f.label, f.options, list, max = 99, ordered = f.ordered, onDismiss = { open = false }) { set(ja(it)) }
        }
        is F.Info -> InfoRow(f.label, v?.toString() ?: "—")
    }
}

/** A loaded settings answer with sections: shows each with its form. */
@Composable
fun SettingsLoaded(load: LoadState<JSONObject>, content: @Composable (JSONObject) -> Unit) {
    LaunchedEffect(Unit) { }
    LoadView(load) { d -> Column(verticalArrangement = Arrangement.spacedBy(12.dp)) { content(d) } }
}

/** A plain heading inside a settings page. */
@Composable
fun SettingsNote(text: String) = Text(text, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
