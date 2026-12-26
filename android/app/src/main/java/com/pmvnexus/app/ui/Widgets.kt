package com.pmvnexus.app.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage

/** What the app's frame offers a page: open the menu. */
class Shell(val openMenu: () -> Unit)
val LocalShell = staticCompositionLocalOf { Shell {} }

/** A page: its bar (back arrow, or the menu on a root page), title, actions; content gets the padding. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Screen(
    title: String,
    subtitle: String = "",
    actions: @Composable RowScope.() -> Unit = {},
    floating: @Composable () -> Unit = {},
    bottom: @Composable () -> Unit = {},
    titleContent: (@Composable () -> Unit)? = null,   // 4.5.0: in place of the title (a search box), between the menu and the actions
    content: @Composable (PaddingValues) -> Unit,
) {
    val nav = LocalNav.current
    val shell = LocalShell.current
    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    if (titleContent != null) titleContent() else Column {
                        Text(title, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        if (subtitle.isNotEmpty()) Text(subtitle, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                },
                navigationIcon = {
                    if (nav.stack.size > 1) IconButton(onClick = { nav.back() }) { Icon(Ic.Back, contentDescription = "Back") }
                    else IconButton(onClick = shell.openMenu) { Icon(Ic.Menu, contentDescription = "Menu") }
                },
                actions = actions,
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            )
        },
        floatingActionButton = floating,
        bottomBar = bottom,
        containerColor = MaterialTheme.colorScheme.background,
        content = content,
    )
}

@Composable
fun Loading(modifier: Modifier = Modifier.fillMaxSize()) {
    Box(modifier, contentAlignment = Alignment.Center) { CircularProgressIndicator() }
}

@Composable
fun ErrorBox(text: String, onRetry: (() -> Unit)? = null, modifier: Modifier = Modifier.fillMaxWidth()) {
    Column(modifier.padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Text(text, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
        if (onRetry != null) OutlinedButton(onClick = onRetry, modifier = Modifier.padding(top = 12.dp)) { Text("Try again") }
    }
}

@Composable
fun Empty(text: String, icon: ImageVector? = null, modifier: Modifier = Modifier.fillMaxWidth(), action: (@Composable () -> Unit)? = null) {
    Column(modifier.padding(32.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        if (icon != null) Icon(icon, null, Modifier.size(40.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 8.dp))
        if (action != null) Box(Modifier.padding(top = 12.dp)) { action() }
    }
}

/** Shows the spinner, the error or the content of a load; pull down to load again. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun <T> LoadView(state: LoadState<T>, modifier: Modifier = Modifier.fillMaxSize(), content: @Composable (T) -> Unit) {
    val data = state.data
    when {
        data != null -> PullToRefreshBox(isRefreshing = state.loading, onRefresh = { state.reload() }, modifier = modifier) { content(data) }
        state.error.isNotEmpty() -> ErrorBox(state.error, onRetry = { state.reload() })
        else -> Loading(modifier)
    }
}

/** A picture from the server (or a file), loaded with the session. */
@Composable
fun Thumb(model: Any?, modifier: Modifier = Modifier, contentScale: ContentScale = ContentScale.Crop, description: String? = null) {
    val app = LocalApp.current
    if (model == null || (model is String && model.isEmpty())) {
        Box(modifier.background(MaterialTheme.colorScheme.surfaceVariant))
        return
    }
    AsyncImage(model = model, contentDescription = description, imageLoader = app.imageLoader, contentScale = contentScale,
        modifier = modifier.background(MaterialTheme.colorScheme.surfaceVariant))
}

/** A small rounded label (a tag, a performer, a status). */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun Chip(text: String, color: Color? = null, selected: Boolean = false, icon: ImageVector? = null, dashed: Boolean = false,
         onLongClick: (() -> Unit)? = null, onClick: (() -> Unit)? = null) {
    val c = color ?: MaterialTheme.colorScheme.onSurfaceVariant
    val shape = RoundedCornerShape(50)
    var m = Modifier.clip(shape)
    if (onClick != null || onLongClick != null) m = m.combinedClickable(onClick = { onClick?.invoke() }, onLongClick = onLongClick)
    Row(
        m.background(if (selected) c.copy(alpha = 0.25f) else c.copy(alpha = 0.10f))
            .border(BorderStroke(1.dp, c.copy(alpha = if (selected) 0.9f else if (dashed) 0.35f else 0.5f)), shape)
            .padding(horizontal = 10.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (icon != null) Icon(icon, null, Modifier.size(13.dp).padding(end = 2.dp), tint = c)
        Text(text, color = if (color != null) c else MaterialTheme.colorScheme.onSurface, style = MaterialTheme.typography.labelMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun Chips(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    FlowRow(modifier, horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) { content() }
}

/** A badge on a picture (length, quality). */
@Composable
fun Badge(text: String, modifier: Modifier = Modifier, color: Color = Color(0xCC000000), textColor: Color = Color.White) {
    Text(text, color = textColor, fontSize = 11.sp, fontWeight = FontWeight.SemiBold,
        modifier = modifier.clip(RoundedCornerShape(4.dp)).background(color).padding(horizontal = 5.dp, vertical = 1.dp))
}

@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier, trailing: (@Composable () -> Unit)? = null) {
    Row(modifier.fillMaxWidth().padding(top = 16.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(text, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary, modifier = Modifier.weight(1f))
        trailing?.invoke()
    }
}

/** A card-like block with a title. */
@Composable
fun Panel(title: String = "", modifier: Modifier = Modifier, subtitle: String = "", actions: (@Composable RowScope.() -> Unit)? = null, content: @Composable () -> Unit) {
    Surface(modifier.fillMaxWidth(), shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
        Column(Modifier.padding(14.dp)) {
            if (title.isNotEmpty() || actions != null) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        if (title.isNotEmpty()) Text(title, style = MaterialTheme.typography.titleMedium)
                        if (subtitle.isNotEmpty()) Text(subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    if (actions != null) Row(verticalAlignment = Alignment.CenterVertically, content = actions)
                }
                Spacer(Modifier.size(8.dp))
            }
            content()
        }
    }
}

@Composable
fun InfoRow(label: String, value: String, modifier: Modifier = Modifier) {
    if (value.isEmpty()) return
    Row(modifier.fillMaxWidth().padding(vertical = 3.dp)) {
        Text(label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.width(140.dp))
        Text(value, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
    }
}

@Composable
fun Hint(text: String, modifier: Modifier = Modifier) {
    if (text.isNotEmpty()) Text(text, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = modifier.padding(vertical = 2.dp))
}

@Composable
fun Pill(text: String, color: Color, modifier: Modifier = Modifier) {
    Text(text, color = color, style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.SemiBold,
        modifier = modifier.clip(RoundedCornerShape(50)).background(color.copy(alpha = 0.15f)).padding(horizontal = 8.dp, vertical = 2.dp))
}

/** ⋮ with a menu. */
class MenuItem(val label: String, val icon: ImageVector? = null, val danger: Boolean = false, val enabled: Boolean = true, val onClick: () -> Unit)

@Composable
fun OverflowMenu(items: List<MenuItem>, icon: ImageVector = Ic.More, description: String = "More") {
    if (items.isEmpty()) return
    var open by remember { mutableStateOf(false) }
    Box {
        IconButton(onClick = { open = true }) { Icon(icon, contentDescription = description) }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            items.forEach { mi ->
                DropdownMenuItem(
                    text = { Text(mi.label, color = if (mi.danger) MaterialTheme.colorScheme.error else LocalContentColor.current) },
                    leadingIcon = if (mi.icon != null) ({ Icon(mi.icon, null, tint = if (mi.danger) MaterialTheme.colorScheme.error else LocalContentColor.current) }) else null,
                    enabled = mi.enabled,
                    onClick = { open = false; mi.onClick() },
                )
            }
        }
    }
}

// ------------------------------------------------------------------ dialogs
@Composable
fun ConfirmDialog(title: String, text: String = "", confirm: String = "OK", danger: Boolean = false,
                  onDismiss: () -> Unit, extra: (@Composable () -> Unit)? = null, onConfirm: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = if (text.isEmpty() && extra == null) null else ({
            Column {
                if (text.isNotEmpty()) Text(text)
                extra?.invoke()
            }
        }),
        confirmButton = {
            TextButton(onClick = { onConfirm(); onDismiss() }) {
                Text(confirm, color = if (danger) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary)
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

@Composable
fun TextInputDialog(title: String, initial: String = "", label: String = "", confirm: String = "Save", multiline: Boolean = false,
                    keyboard: KeyboardType = KeyboardType.Text, onDismiss: () -> Unit, onConfirm: (String) -> Unit) {
    var text by remember { mutableStateOf(initial) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            OutlinedTextField(text, { text = it }, label = if (label.isEmpty()) null else ({ Text(label) }), singleLine = !multiline,
                minLines = if (multiline) 3 else 1, keyboardOptions = KeyboardOptions(keyboardType = keyboard), modifier = Modifier.fillMaxWidth())
        },
        confirmButton = { TextButton(onClick = { onConfirm(text); onDismiss() }) { Text(confirm) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

/** Pick one of a few. options: value to label. */
@Composable
fun ChoiceDialog(title: String, options: List<Pair<String, String>>, selected: String, onDismiss: () -> Unit, onPick: (String) -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                options.forEach { (v, label) ->
                    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable { onPick(v); onDismiss() }.padding(vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        RadioButton(selected = v == selected, onClick = null)
                        Text(label, modifier = Modifier.padding(start = 8.dp))
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Close") } },
    )
}

// ------------------------------------------------------------------ form rows (settings)
@Composable
fun SwitchRow(label: String, checked: Boolean, hint: String = "", enabled: Boolean = true, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable(enabled = enabled) { onChange(!checked) }.padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(label, style = MaterialTheme.typography.bodyLarge, color = if (enabled) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
            Hint(hint)
        }
        Switch(checked = checked, onCheckedChange = if (enabled) onChange else null, enabled = enabled, modifier = Modifier.padding(start = 12.dp))
    }
}

@Composable
fun ChoiceRow(label: String, value: String, options: List<Pair<String, String>>, hint: String = "", enabled: Boolean = true, onPick: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    val shown = options.firstOrNull { it.first == value }?.second ?: value
    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable(enabled = enabled) { open = true }.padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(label, style = MaterialTheme.typography.bodyLarge)
            Hint(hint)
        }
        Text(shown, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(start = 12.dp).widthIn(max = 200.dp),
            maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
    if (open) ChoiceDialog(label, options, value, onDismiss = { open = false }, onPick = onPick)
}

@Composable
fun SliderRow(label: String, value: Float, range: ClosedFloatingPointRange<Float>, steps: Int = 0, hint: String = "",
              format: (Float) -> String = { it.toInt().toString() }, onChange: (Float) -> Unit) {
    var v by remember(value) { mutableFloatStateOf(value) }
    Column(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(label, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
            Text(format(v), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.primary)
        }
        Hint(hint)
        Slider(value = v, onValueChange = { v = it }, valueRange = range, steps = steps, onValueChangeFinished = { onChange(v) })
    }
}

/** A text setting: shows the value, edits in a dialog. */
@Composable
fun TextRow(label: String, value: String, hint: String = "", placeholder: String = "", secret: Boolean = false, multiline: Boolean = false,
            keyboard: KeyboardType = KeyboardType.Text, enabled: Boolean = true, onChange: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable(enabled = enabled) { open = true }.padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(label, style = MaterialTheme.typography.bodyLarge)
            Hint(hint)
        }
        Text(if (secret && value.isNotEmpty()) "••••••" else value.ifEmpty { placeholder.ifEmpty { "—" } },
            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.primary,
            modifier = Modifier.padding(start = 12.dp).widthIn(max = 220.dp), maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
    if (open) TextInputDialog(label, if (secret) "" else value, confirm = "Save", multiline = multiline, keyboard = keyboard,
        onDismiss = { open = false }, onConfirm = onChange)
}

@Composable
fun NumberRow(label: String, value: Double, hint: String = "", decimals: Boolean = false, onChange: (Double) -> Unit) {
    TextRow(label, if (decimals) value.toString() else value.toLong().toString(), hint = hint,
        keyboard = if (decimals) KeyboardType.Decimal else KeyboardType.Number) { t -> t.trim().replace(',', '.').toDoubleOrNull()?.let(onChange) }
}

/** A text field always shown (forms). */
@Composable
fun Field(value: String, onChange: (String) -> Unit, label: String, modifier: Modifier = Modifier.fillMaxWidth(), placeholder: String = "",
          secret: Boolean = false, multiline: Boolean = false, keyboard: KeyboardType = KeyboardType.Text, enabled: Boolean = true,
          imeAction: ImeAction = ImeAction.Default, onDone: (() -> Unit)? = null, supporting: String = "") {
    OutlinedTextField(
        value = value, onValueChange = onChange, label = { Text(label) }, modifier = modifier, enabled = enabled,
        placeholder = if (placeholder.isEmpty()) null else ({ Text(placeholder) }),
        singleLine = !multiline, minLines = if (multiline) 3 else 1,
        visualTransformation = if (secret) PasswordVisualTransformation() else androidx.compose.ui.text.input.VisualTransformation.None,
        keyboardOptions = KeyboardOptions(keyboardType = if (secret) KeyboardType.Password else keyboard, imeAction = if (onDone != null) ImeAction.Done else imeAction),
        keyboardActions = KeyboardActions(onDone = { onDone?.invoke() }, onSearch = { onDone?.invoke() }),
        supportingText = if (supporting.isEmpty()) null else ({ Text(supporting) }),
    )
}

/**
 * A list of names (tags, performers, music...): chips with ×, a field to add one, suggestions from
 * what's known while typing.
 */
@Composable
fun NamesEditor(label: String, values: List<String>, suggestions: List<String> = emptyList(), color: Color? = null,
                transform: (String) -> String = { it }, onChange: (List<String>) -> Unit) {
    var text by remember { mutableStateOf("") }
    val matches = remember(text, suggestions, values) {
        if (text.length < 1) emptyList() else {
            val q = text.trim().lowercase()
            suggestions.asSequence().filter { s -> s.lowercase().contains(q) && values.none { it.equals(s, true) } }.take(8).toList()
        }
    }
    fun add(v: String) {
        val x = transform(v.trim())
        if (x.isNotEmpty() && values.none { it.equals(x, true) }) onChange(values + x)
        text = ""
    }
    Column(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
        Text(label, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (values.isNotEmpty()) {
            Chips(Modifier.padding(vertical = 6.dp)) {
                values.forEach { v -> Chip("$v  ×", color = color) { onChange(values.filterNot { it == v }) } }
            }
        }
        OutlinedTextField(text, { text = it }, placeholder = { Text("Add…") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done), keyboardActions = KeyboardActions(onDone = { add(text) }),
            trailingIcon = { if (text.isNotBlank()) IconButton(onClick = { add(text) }) { Icon(Ic.Plus, "Add") } })
        if (matches.isNotEmpty()) {
            Chips(Modifier.padding(top = 6.dp)) { matches.forEach { s -> Chip(s, icon = Ic.Plus) { add(s) } } }
        }
    }
}

/** A row of segment buttons (pick one). */
@Composable
fun Segments(options: List<Pair<String, String>>, selected: String, modifier: Modifier = Modifier, onPick: (String) -> Unit) {
    Row(modifier.clip(RoundedCornerShape(50)).border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(50))) {
        options.forEachIndexed { i, (v, label) ->
            val on = v == selected
            Text(label, style = MaterialTheme.typography.labelLarge,
                color = if (on) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.background(if (on) MaterialTheme.colorScheme.primary else Color.Transparent)
                    .clickable { onPick(v) }.padding(horizontal = 14.dp, vertical = 7.dp))
            if (i < options.lastIndex && !on && options[i + 1].first != selected) Box(Modifier.width(1.dp).heightIn(min = 30.dp).background(MaterialTheme.colorScheme.outline))
        }
    }
}

@Composable
fun PrimaryButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, icon: ImageVector? = null, danger: Boolean = false, onClick: () -> Unit) {
    Button(onClick = onClick, enabled = enabled, modifier = modifier,
        colors = if (danger) ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error, contentColor = MaterialTheme.colorScheme.onError) else ButtonDefaults.buttonColors()) {
        if (icon != null) { Icon(icon, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)) }
        Text(text)
    }
}

@Composable
fun GhostButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, icon: ImageVector? = null, danger: Boolean = false, onClick: () -> Unit) {
    OutlinedButton(onClick = onClick, enabled = enabled, modifier = modifier,
        colors = if (danger) ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error) else ButtonDefaults.outlinedButtonColors()) {
        if (icon != null) { Icon(icon, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)) }
        Text(text)
    }
}

@Composable
fun Divider(modifier: Modifier = Modifier) = HorizontalDivider(modifier.padding(vertical = 8.dp), color = MaterialTheme.colorScheme.outlineVariant)

/** A colour dot. */
@Composable
fun Dot(color: Color, size: Dp = 10.dp, modifier: Modifier = Modifier) {
    Box(modifier.size(size).clip(CircleShape).background(color))
}

/** Padding for list pages (keeps clear of the bottom bar). */
val ListPadding = PaddingValues(start = 12.dp, end = 12.dp, top = 8.dp, bottom = 96.dp)


/** 4.5.0: one line that shrinks its letters (down to 70 %) to fit its width instead of being cut off. */
@Composable
fun FitText(text: String, style: androidx.compose.ui.text.TextStyle = MaterialTheme.typography.labelMedium) {
    val measurer = androidx.compose.ui.text.rememberTextMeasurer()
    androidx.compose.foundation.layout.BoxWithConstraints(contentAlignment = Alignment.Center) {
        val max = constraints.maxWidth
        val size = remember(text, style, max) {
            var k = 1f
            while (k > 0.7f && measurer.measure(text, style.copy(fontSize = style.fontSize * k), maxLines = 1, softWrap = false).size.width > max) k -= 0.05f
            style.fontSize * k
        }
        Text(text, style = style.copy(fontSize = size), maxLines = 1, softWrap = false, overflow = TextOverflow.Clip)
    }
}
