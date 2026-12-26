package com.pmvnexus.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pmvnexus.app.Api
import com.pmvnexus.app.bool
import com.pmvnexus.app.copy
import com.pmvnexus.app.dbl
import com.pmvnexus.app.int
import com.pmvnexus.app.jo
import com.pmvnexus.app.num
import com.pmvnexus.app.obj
import com.pmvnexus.app.objs
import com.pmvnexus.app.str
import com.pmvnexus.app.strs
import kotlinx.coroutines.delay
import org.json.JSONObject

/** Management: the pages you may open. */
@Composable
fun ManagementScreen() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val tabs = Places.adminTabs.filter { it.allowed(app.session) }
    Screen(title = "Management") { pad ->
        LazyVerticalGrid(GridCells.Adaptive(160.dp), Modifier.padding(pad), contentPadding = ListPadding,
            horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(tabs, key = { it.key }) { t ->
                Surface(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable { nav.go(Route.Admin(t.key)) },
                    shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.surface,
                    border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
                    Column(Modifier.padding(16.dp)) {
                        Icon(t.icon, null, Modifier.size(28.dp), tint = MaterialTheme.colorScheme.primary)
                        Text(t.label, style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 8.dp))
                    }
                }
            }
        }
    }
}

@Composable
fun AdminScreen(tab: String) {
    val app = LocalApp.current
    val t = Places.adminTabs.firstOrNull { it.key == tab }
    Screen(title = t?.label ?: "Management") { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            if (t == null || !t.allowed(app.session)) { Empty("You may not open this page.", Ic.Lock); return@Column }
            when (tab) {
                "users" -> UsersTab()
                "duplicates" -> DuplicatesTab()
                "names" -> NamesTab()
                "songs" -> SongsTab()
                "faces" -> FacesTab()
                "maintenance" -> MaintenanceTab()
                "scheduler" -> SchedulerTab()
                "backups" -> BackupsTab()
                "monitoring" -> LiveJsonTab(listOf("/api/monitoring/memory", "/api/stats/machine"), every = 4000)
                "stats" -> StatsTab()
                "logs" -> LogsTab()
                "tools" -> ToolsTab()
            }
        }
    }
}

@Composable
private fun Scroll(content: @Composable () -> Unit) {
    Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 12.dp).padding(bottom = 96.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) { content() }
}

// ------------------------------------------------------------------ users, roles, groups
@Composable
private fun UsersTab() {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val load = rememberLoad("access") { app.api.get("/api/access") }
    var newUser by remember { mutableStateOf(false) }
    var editAccess by remember { mutableStateOf<JSONObject?>(null) }
    var editRole by remember { mutableStateOf<JSONObject?>(null) }
    var editGroup by remember { mutableStateOf<JSONObject?>(null) }
    var resetFor by remember { mutableStateOf<JSONObject?>(null) }
    var renameFor by remember { mutableStateOf<JSONObject?>(null) }
    LoadView(load) { d ->
        val catalog = d.objs("catalog").map { it.str("key") to "${it.str("area")} · ${it.str("label")}" }
        Scroll {
            Panel("People", actions = { TextButton(onClick = { newUser = true }) { Text("New") } }) {
                Column {
                    d.objs("users").forEach { u ->
                        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 4.dp)) {
                            Column(Modifier.weight(1f)) {
                                Text(u.str("username") + if (!u.bool("is_active", true)) " (disabled)" else "", style = MaterialTheme.typography.bodyLarge)
                                Hint(listOfNotNull(u.str("role"), u.num("last_login_at")?.let { "last in " + Fmt.ago(it) }).joinToString(" · "))
                            }
                            if (u.str("role") != "admin") OverflowMenu(listOf(
                                MenuItem("Access…", Ic.Key) { editAccess = u },
                                MenuItem(if (u.bool("is_active", true)) "Disable" else "Enable", Ic.Lock) {
                                    entry.task(context, "Saved") { app.api.patch("/api/users/${Api.enc(u.str("id"))}", jo("is_active" to !u.bool("is_active", true))); load.reload(true) }
                                },
                                MenuItem("Rename", Ic.Edit) { renameFor = u },
                                MenuItem("Reset password", Ic.Key) { resetFor = u },
                                MenuItem("Delete", Ic.Trash, danger = true) { entry.task(context, "Deleted") { app.api.delete("/api/users/${Api.enc(u.str("id"))}"); load.reload(true) } },
                            )) else OverflowMenu(listOf(MenuItem("Rename", Ic.Edit) { renameFor = u }, MenuItem("Reset password", Ic.Key) { resetFor = u }))
                        }
                    }
                }
            }
            Panel("Roles", actions = { TextButton(onClick = { editRole = jo("name" to "", "permissions" to emptyList<String>(), "new" to true) }) { Text("New") } }) {
                Column {
                    d.objs("roles").forEach { r ->
                        Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable(enabled = r.strs("permissions") != listOf("*")) { editRole = r }.padding(vertical = 6.dp)) {
                            Column(Modifier.weight(1f)) {
                                Text(r.str("name"))
                                Hint(if (r.strs("permissions") == listOf("*")) "Everything" else "${r.strs("permissions").size} permissions · ${r.int("users")} people")
                            }
                        }
                    }
                }
            }
            Panel("Groups", actions = { TextButton(onClick = { editGroup = jo("id" to "", "name" to "", "description" to "", "permissions" to emptyList<String>(), "members" to emptyList<String>()) }) { Text("New") } }) {
                Column {
                    val groups = d.objs("groups")
                    if (groups.isEmpty()) Hint("A group gives its members extra permissions.")
                    groups.forEach { g ->
                        Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).clickable { editGroup = g }.padding(vertical = 6.dp)) {
                            Column(Modifier.weight(1f)) { Text(g.str("name")); Hint("${g.strs("members").size} people · ${g.strs("permissions").size} permissions") }
                        }
                    }
                }
            }
        }
        if (newUser) {
            var name by remember { mutableStateOf("") }
            var pw by remember { mutableStateOf("") }
            var role by remember { mutableStateOf("user") }
            AlertDialog(onDismissRequest = { newUser = false }, title = { Text("New account") },
                text = {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Field(name, { name = it }, "Username"); Field(pw, { pw = it }, "Password", secret = true)
                        ChoiceRow("Role", role, d.objs("roles").map { it.str("name") }.filter { it != "admin" }.map { it to it }) { role = it }
                    }
                },
                confirmButton = { TextButton(enabled = name.isNotBlank() && pw.isNotEmpty(), onClick = {
                    entry.task(context, "Account made") { app.api.post("/api/users", jo("username" to name.trim(), "password" to pw, "role" to role)); newUser = false; load.reload(true) }
                }) { Text("Make") } },
                dismissButton = { TextButton(onClick = { newUser = false }) { Text("Cancel") } })
        }
        editAccess?.let { u ->
            var role by remember(u) { mutableStateOf(u.str("role")) }
            var groups by remember(u) { mutableStateOf(u.strs("groups")) }
            var extra by remember(u) { mutableStateOf(u.strs("permissions")) }
            var pickGroups by remember { mutableStateOf(false) }
            var pickPerms by remember { mutableStateOf(false) }
            AlertDialog(onDismissRequest = { editAccess = null }, title = { Text("Access of ${u.str("username")}") },
                text = {
                    Column {
                        ChoiceRow("Role", role, d.objs("roles").map { it.str("name") }.filter { it != "admin" }.map { it to it }) { role = it }
                        ChoiceLikeRow("Groups", groups.mapNotNull { gid -> d.objs("groups").firstOrNull { it.str("id") == gid }?.str("name") }.joinToString(", ").ifEmpty { "None" }) { pickGroups = true }
                        ChoiceLikeRow("Extra permissions", "${extra.size}") { pickPerms = true }
                        Hint("What they may do: " + u.strs("effective").size + " permissions now.")
                    }
                },
                confirmButton = { TextButton(onClick = {
                    entry.task(context, "Saved") { app.api.put("/api/users/${Api.enc(u.str("id"))}/access", jo("role" to role, "groups" to groups, "permissions" to extra)); editAccess = null; load.reload(true) }
                }) { Text("Save") } },
                dismissButton = { TextButton(onClick = { editAccess = null }) { Text("Cancel") } })
            if (pickGroups) OrderPickDialog("Groups", d.objs("groups").map { it.str("id") to it.str("name") }, groups, 99, ordered = false, onDismiss = { pickGroups = false }) { groups = it }
            if (pickPerms) OrderPickDialog("Extra permissions", catalog, extra, 99, ordered = false, onDismiss = { pickPerms = false }) { extra = it }
        }
        editRole?.let { r ->
            var name by remember(r) { mutableStateOf(r.str("name")) }
            var perms by remember(r) { mutableStateOf(r.strs("permissions")) }
            var pick by remember { mutableStateOf(false) }
            val isNew = r.bool("new")
            AlertDialog(onDismissRequest = { editRole = null }, title = { Text(if (isNew) "New role" else "Role ${r.str("name")}") },
                text = {
                    Column {
                        if (isNew) Field(name, { name = it }, "Name")
                        ChoiceLikeRow("Permissions", "${perms.size}") { pick = true }
                        perms.forEach { p -> Hint("• " + (catalog.firstOrNull { it.first == p }?.second ?: p)) }
                    }
                },
                confirmButton = { TextButton(enabled = name.isNotBlank(), onClick = {
                    entry.task(context, "Saved") {
                        if (isNew) app.api.post("/api/roles", jo("name" to name.trim(), "permissions" to perms))
                        else app.api.put("/api/roles/${Api.enc(r.str("name"))}", jo("name" to r.str("name"), "permissions" to perms))
                        editRole = null; load.reload(true)
                    }
                }) { Text("Save") } },
                dismissButton = {
                    Row {
                        if (!isNew && !r.bool("builtin")) TextButton(onClick = { entry.task(context, "Deleted") { app.api.delete("/api/roles/${Api.enc(r.str("name"))}"); editRole = null; load.reload(true) } }) { Text("Delete", color = MaterialTheme.colorScheme.error) }
                        TextButton(onClick = { editRole = null }) { Text("Cancel") }
                    }
                })
            if (pick) OrderPickDialog("Permissions", catalog, perms, 99, ordered = false, onDismiss = { pick = false }) { perms = it }
        }
        editGroup?.let { g ->
            var name by remember(g) { mutableStateOf(g.str("name")) }
            var desc by remember(g) { mutableStateOf(g.str("description")) }
            var perms by remember(g) { mutableStateOf(g.strs("permissions")) }
            var members by remember(g) { mutableStateOf(g.strs("members")) }
            var pick by remember { mutableStateOf("") }
            val isNew = g.str("id").isEmpty()
            AlertDialog(onDismissRequest = { editGroup = null }, title = { Text(if (isNew) "New group" else "Group") },
                text = {
                    Column {
                        Field(name, { name = it }, "Name"); Field(desc, { desc = it }, "Description", modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                        ChoiceLikeRow("Permissions", "${perms.size}") { pick = "perms" }
                        ChoiceLikeRow("Members", members.mapNotNull { id -> d.objs("users").firstOrNull { it.str("id") == id }?.str("username") }.joinToString(", ").ifEmpty { "None" }) { pick = "members" }
                    }
                },
                confirmButton = { TextButton(enabled = name.isNotBlank(), onClick = {
                    val body = jo("name" to name.trim(), "description" to desc, "permissions" to perms, "members" to members)
                    entry.task(context, "Saved") {
                        if (isNew) app.api.post("/api/groups", body) else app.api.put("/api/groups/${Api.enc(g.str("id"))}", body)
                        editGroup = null; load.reload(true)
                    }
                }) { Text("Save") } },
                dismissButton = {
                    Row {
                        if (!isNew) TextButton(onClick = { entry.task(context, "Deleted") { app.api.delete("/api/groups/${Api.enc(g.str("id"))}"); editGroup = null; load.reload(true) } }) { Text("Delete", color = MaterialTheme.colorScheme.error) }
                        TextButton(onClick = { editGroup = null }) { Text("Cancel") }
                    }
                })
            if (pick == "perms") OrderPickDialog("Permissions", catalog, perms, 99, ordered = false, onDismiss = { pick = "" }) { perms = it }
            if (pick == "members") OrderPickDialog("Members", d.objs("users").map { it.str("id") to it.str("username") }, members, 999, ordered = false, onDismiss = { pick = "" }) { members = it }
        }
        resetFor?.let { u ->
            TextInputDialog("New password for ${u.str("username")}", confirm = "Set", onDismiss = { resetFor = null }) { pw ->
                if (pw.isNotEmpty()) entry.task(context, "Password set") { app.api.post("/api/users/${Api.enc(u.str("id"))}/reset-password", jo("new_password" to pw)) }
            }
        }
        renameFor?.let { u ->
            TextInputDialog("Rename ${u.str("username")}", initial = u.str("username"), onDismiss = { renameFor = null }) { n ->
                if (n.isNotBlank()) entry.task(context, "Renamed") { app.api.patch("/api/users/${Api.enc(u.str("id"))}", jo("username" to n.trim())); load.reload(true) }
            }
        }
    }
}

// ------------------------------------------------------------------ duplicates
@Composable
private fun DuplicatesTab() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var min by keepState("min") { 75f }
    var view by keepState("view") { "open" }
    val load = rememberLoad("dups", min, view) {
        when (view) {
            "merged" -> app.api.get("/api/library/issues/merged")
            "not" -> app.api.get("/api/library/issues/not-duplicates")
            else -> app.api.get("/api/library/issues", "min_percentage" to min.toDouble())
        }
    }
    val status = rememberLoad("dupStatus") { app.api.get("/api/library/issues/scan-status") }
    LaunchedEffect(Unit) { while (true) { delay(5000); status.reload(true) } }
    Column {
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("open" to "To look at", "merged" to "Removed copies", "not" to "Not duplicates").forEach { (k, l) -> Chip(l, color = MaterialTheme.colorScheme.primary, selected = view == k) { view = k } }
            Chip("Scan now", icon = Ic.Refresh) { entry.task(context, "Scanning — see Tasks") { app.api.post("/api/library/issues/scan"); status.reload(true) } }
        }
        status.data?.let { s -> if (s.bool("running")) Hint("Scanning… " + listOfNotNull(s.num("done")?.toInt(), s.num("total")?.toInt()).joinToString(" / "), Modifier.padding(horizontal = 12.dp)) }
        if (view == "open") SliderRow("Alike at least", min, 50f..100f, steps = 9, format = { "${it.toInt()} %" }) { min = it }
        LoadView(load) { d ->
            LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(10.dp)) {
                when (view) {
                    "open" -> {
                        val issues = d.objs("issues")
                        if (issues.isEmpty()) item { Empty("No duplicates found.", Ic.Copy) }
                        items(issues.size) { i ->
                            val g = issues[i]
                            val itemsOf = g.objs("items")
                            val best = g.objs("pairs").maxOfOrNull { it.dbl("match_percentage") }
                            Panel("${itemsOf.size} copies" + (best?.let { " · ${it.toInt()} % alike" } ?: "")) {
                                Column {
                                    itemsOf.forEach { v ->
                                        Row(verticalAlignment = Alignment.CenterVertically) {
                                            androidx.compose.foundation.layout.Box(Modifier.weight(1f)) { VideoRow(v, thumbWidth = 110) { nav.go(Route.Video(v.str("id"))) } }
                                            TextButton(onClick = {
                                                entry.task(context, "Kept; the others were removed") {
                                                    app.api.post("/api/library/issues/merge", jo("keep_id" to v.str("id"), "merge_ids" to itemsOf.map { it.str("id") }.filter { it != v.str("id") }))
                                                    load.reload(true)
                                                }
                                            }) { Text("Keep") }
                                        }
                                        Hint(listOf(v.str("tech_resolution"), v.str("tech_codec"), v.str("tech_filesize"), v.str("tech_duration")).filter { it.isNotEmpty() }.joinToString(" · "))
                                    }
                                    TextButton(onClick = { entry.task(context, "Not shown again") { app.api.post("/api/library/issues/ignore", jo("issue_type" to "duplicate", "item_ids" to itemsOf.map { it.str("id") })); load.reload(true) } }) { Text("Not duplicates") }
                                }
                            }
                        }
                    }
                    "merged" -> {
                        val list = d.objs("items").ifEmpty { d.objs("merged") }
                        if (list.isEmpty()) item { Empty("No removed copies.", Ic.Copy) }
                        items(list.size) { i ->
                            val m = list[i]
                            Panel(m.str("merged_title").ifEmpty { m.str("title").ifEmpty { m.str("id") } }, subtitle = "Kept: " + m.obj("kept").str("title").ifEmpty { m.str("merged_into") }) {
                                Row {
                                    TextButton(onClick = { entry.task(context, "Brought back") { app.api.post("/api/library/issues/merged/${Api.enc(m.str("id"))}/bring-back", jo("mode" to "undo")); load.reload(true) } }) { Text("Bring back") }
                                    TextButton(onClick = { entry.task(context, "Swapped") { app.api.post("/api/library/issues/merged/${Api.enc(m.str("id"))}/bring-back", jo("mode" to "swap")); load.reload(true) } }) { Text("Swap with the kept one") }
                                }
                            }
                        }
                    }
                    else -> {
                        val list = d.objs("items").ifEmpty { d.objs("groups") }
                        if (list.isEmpty()) item { Empty("Nothing marked as not duplicates.", Ic.Copy) }
                        items(list.size) { i ->
                            val g = list[i]
                            val ids = g.strs("item_ids").ifEmpty { g.objs("items").map { it.str("id") } }
                            Panel(g.objs("items").joinToString(" / ") { it.str("title") }.ifEmpty { ids.joinToString(", ") }) {
                                TextButton(onClick = { entry.task(context, "Shown again") { app.api.post("/api/library/issues/not-duplicates/show-again", jo("item_ids" to ids)); load.reload(true) } }) { Text("Show again") }
                            }
                        }
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ names
@Composable
private fun NamesTab() {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var field by keepState("field") { "tags" }
    var q by keepState("q") { "" }
    var part by keepState("part") { "names" }
    val load = rememberLoad("names", field) { app.api.get("/api/names", "field" to field) }
    val typos = rememberLoad("typos", field, part) { if (part == "typos") app.api.get("/api/names/typos", "field" to field) else JSONObject() }
    var pick by remember { mutableStateOf<JSONObject?>(null) }
    Column {
        Segments(listOf("tags" to "Tags", "performers" to "Performers", "music" to "Music"), field, Modifier.padding(horizontal = 12.dp, vertical = 4.dp)) { field = it }
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("names" to "Names", "typos" to "Likely typos", "rules" to "Remembered fixes", "dropped" to "Removed").forEach { (k, l) -> Chip(l, color = MaterialTheme.colorScheme.primary, selected = part == k) { part = k } }
        }
        if (part == "names") Field(q, { q = it }, "Find", modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp))
        LoadView(load) { d ->
            LazyColumn(contentPadding = ListPadding) {
                when (part) {
                    "names" -> {
                        val names = d.objs("names").filter { q.isBlank() || it.str("value").contains(q.trim(), true) }
                        items(names.size) { i ->
                            val n = names[i]
                            Row(Modifier.fillMaxWidth().clickable { pick = n }.padding(vertical = 8.dp)) {
                                Text(n.str("shown").ifEmpty { n.str("value") }, modifier = Modifier.weight(1f))
                                Text("${n.int("count")}", color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                    "typos" -> {
                        val pairs = typos.data?.objs("pairs").orEmpty()
                        if (typos.data == null) item { Loading(Modifier.fillMaxWidth().padding(16.dp)) }
                        else if (pairs.isEmpty()) item { Empty("No likely typos.", Ic.Check) }
                        items(pairs.size) { i ->
                            val p = pairs[i]
                            Panel {
                                Column {
                                    Text("${p.str("a")} (${p.int("a_count")})  ·  ${p.str("b")} (${p.int("b_count")})")
                                    Row {
                                        TextButton(onClick = { entry.task(context, "Merged") { app.api.post("/api/names/rename", jo("field" to field, "old" to p.str("a"), "new" to p.str("b"), "remember" to true)); load.reload(true); typos.reload(true) } }) { Text("→ ${p.str("b")}") }
                                        TextButton(onClick = { entry.task(context, "Merged") { app.api.post("/api/names/rename", jo("field" to field, "old" to p.str("b"), "new" to p.str("a"), "remember" to true)); load.reload(true); typos.reload(true) } }) { Text("→ ${p.str("a")}") }
                                    }
                                }
                            }
                        }
                    }
                    "rules" -> {
                        val rules = d.objs("rules")
                        if (rules.isEmpty()) item { Empty("No remembered fixes.", Ic.Check) }
                        items(rules.size) { i ->
                            val r = rules[i]
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text("${r.str("old")} → ${r.str("new")}", modifier = Modifier.weight(1f))
                                TextButton(onClick = { entry.task(context, "Forgotten") { app.api.post("/api/names/rules/delete", jo("field" to field, "old" to r.str("old"))); load.reload(true) } }) { Text("Forget") }
                            }
                        }
                    }
                    else -> {
                        val dropped = d.objs("dropped")
                        if (dropped.isEmpty()) item { Empty("Nothing removed.", Ic.Check) }
                        items(dropped.size) { i ->
                            val r = dropped[i]
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) { Text(r.str("name")); Hint("${r.int("videos")} videos · ${Fmt.ago(r.num("at"))} · ${r.str("by")}") }
                                TextButton(onClick = { entry.task(context, "Put back") { app.api.post("/api/names/dropped/restore", jo("field" to field, "name" to r.str("name"))); load.reload(true) } }) { Text("Put back") }
                            }
                        }
                    }
                }
            }
        }
    }
    pick?.let { n ->
        var newName by remember(n) { mutableStateOf(n.str("value")) }
        var remember_ by remember(n) { mutableStateOf(true) }
        var confirmDrop by remember { mutableStateOf(false) }
        AlertDialog(onDismissRequest = { pick = null }, title = { Text(n.str("value")) },
            text = {
                Column {
                    Hint("${n.int("count")} videos. Rename it — to an existing name to merge them.")
                    Field(newName, { newName = it }, "New name")
                    SwitchRow("Remember the fix", remember_, hint = "New videos with the old name get the new one.") { remember_ = it }
                    if (field == "performers") Hint("To merge a performer into another one with a profile, use their page → Merge into… on the web.")
                }
            },
            confirmButton = { TextButton(enabled = newName.isNotBlank() && newName != n.str("value"), onClick = {
                entry.task(context, "Renamed") { app.api.post("/api/names/rename", jo("field" to field, "old" to n.str("value"), "new" to newName.trim(), "remember" to remember_)); pick = null; load.reload(true) }
            }) { Text("Rename") } },
            dismissButton = { Row {
                TextButton(onClick = { confirmDrop = true }) { Text("Remove from every video", color = MaterialTheme.colorScheme.error) }
                TextButton(onClick = { pick = null }) { Text("Cancel") }
            } })
        if (confirmDrop) ConfirmDialog("Remove “${n.str("value")}” from ${n.int("count")} videos?", confirm = "Remove", danger = true, onDismiss = { confirmDrop = false }) {
            entry.task(context, "Removed") { app.api.post("/api/names/drop", jo("field" to field, "name" to n.str("value"))); pick = null; load.reload(true) }
        }
    }
}

// ------------------------------------------------------------------ songs
@Composable
private fun SongsTab() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val load = rememberLoad("songs") { app.api.get("/api/songs") }
    OnLive { load.reload(true) }
    LoadView(load) { d ->
        Scroll {
            Panel("Songs", subtitle = d.obj("counts")?.let { c -> c.keys().asSequence().joinToString(" · ") { "${readableKey(it)} ${c.opt(it)}" } } ?: "",
                actions = { TextButton(onClick = { entry.task(context, "Listening — see Tasks") { app.api.post("/api/songs/scan-now"); load.reload(true) } }) { Text("Scan now") } }) {
                Column {
                    val videos = d.objs("videos")
                    if (videos.isEmpty()) Hint("No songs waiting for you.")
                    videos.forEach { v ->
                        Text(v.str("title"), style = MaterialTheme.typography.titleSmall, modifier = Modifier.clickable { nav.go(Route.Video(v.str("item_id"))) }.padding(top = 8.dp))
                        if (v.strs("music").isNotEmpty()) Hint("Music now: " + v.strs("music").joinToString(", "))
                        v.objs("suggestions").forEach { s ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) { Text("♪ " + s.str("label")); Hint("${s.int("hits")} of ${s.int("samples")} samples · ${s.str("source")}") }
                                TextButton(onClick = { entry.task(context, "Added") { app.api.post("/api/songs/${s.int("id")}/add", jo("label" to s.str("label"))); load.reload(true) } }) { Text("Add") }
                                TextButton(onClick = { entry.task(context) { app.api.post("/api/songs/${s.int("id")}/dismiss"); load.reload(true) } }) { Text("No") }
                            }
                        }
                    }
                }
            }
            d.obj("settings")?.let { s ->
                SettingsSection("Settings", s, "/api/settings/songs", listOf(
                    F.Choice("method", "How", listOf("shazam" to "Shazam", "shazam_gemini" to "Shazam, then Gemini", "both" to "Shazam and Gemini", "gemini" to "Gemini")),
                    F.Num("interval", "Seconds between samples", "", 5.0, 600.0), F.Num("max_samples", "Samples at most", "", 1.0, 100.0),
                    F.Bool("shazam_retry", "Try Shazam again on a miss"), F.Num("gemini_max_samples", "Gemini samples at most", "", 1.0, 20.0),
                    F.Num("per_run", "Videos per scheduled run", "", 1.0, 500.0), F.Num("rescan_days", "Listen again after", "", 1.0, 3650.0, unit = "days"),
                ), onSaved = { load.reload(true) })
            }
        }
    }
}

// ------------------------------------------------------------------ faces
@Composable
private fun FacesTab() {
    val app = LocalApp.current
    val nav = LocalNav.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val load = rememberLoad("faces") { app.api.get("/api/faces") }
    var status by keepState("status") { "suggested" }
    val matches = rememberLoad("faceMatches", status) { app.api.get("/api/faces/matches", "status" to status, "limit" to 120) }
    LoadView(load) { d ->
        Scroll {
            Panel("Faces", subtitle = if (d.bool("enabled")) (if (d.bool("running")) "Scanning…" else "On") else "Off — switch it on below",
                actions = {
                    if (d.bool("running")) TextButton(onClick = { entry.task(context) { app.api.post("/api/faces/stop"); load.reload(true) } }) { Text("Stop") }
                    else TextButton(onClick = { entry.task(context, "Scanning — see Tasks") { app.api.post("/api/faces/scan", jo("again" to false)); load.reload(true) } }) { Text("Scan") }
                }) { JsonView(d, skip = setOf("settings", "model_files", "models")) }
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("suggested" to "Waiting for you", "approved" to "Approved", "rejected" to "Not them").forEach { (k, l) -> Chip(l, color = MaterialTheme.colorScheme.primary, selected = status == k) { status = k } }
            }
            val list = matches.data?.objs("rows").orEmpty()
            if (matches.data != null && list.isEmpty()) Hint("Nothing here.")
            list.forEach { m ->
                val vid = m.obj("video")
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Thumb(app.api.abs(m.str("crop")), Modifier.width(64.dp).aspectRatio(1f).clip(MaterialTheme.shapes.small))
                    Column(Modifier.weight(1f).padding(start = 8.dp).clickable { vid?.let { nav.go(Route.Video(it.str("id"), startAt = m.num("at"))) } }) {
                        Text(m.obj("performer").str("name"), style = MaterialTheme.typography.bodyMedium)
                        Hint("score ${m.int("score")} · " + (vid?.str("title") ?: ""))
                    }
                    val path = "/api/faces/matches/${Api.enc(vid.str("id"))}/${Api.enc(m.str("performer_id"))}"
                    if (status != "approved") TextButton(onClick = { entry.task(context) { app.api.post(path, jo("action" to "approve")); matches.reload(true) } }) { Text("Yes") }
                    if (status != "rejected") TextButton(onClick = { entry.task(context) { app.api.post(path, jo("action" to "reject")); matches.reload(true) } }) { Text("No") }
                    if (status != "suggested") TextButton(onClick = { entry.task(context) { app.api.post(path, jo("action" to "undo")); matches.reload(true) } }) { Text("Undo") }
                }
            }
            d.obj("settings")?.let { s ->
                SettingsSection("Settings", s, "/api/settings/faces", listOf(
                    F.Bool("enabled", "Recognise performers by face"), F.Bool("scan_new", "New videos too"),
                    F.Num("suggest_score", "Suggest from score", "", 0.0, 100.0), F.Num("auto_approve_score", "Approve by itself from score (100 = never)", "", 0.0, 100.0),
                    F.Num("max_per_video", "Suggestions per video at most", "", 1.0, 20.0),
                    F.Picks("genders", "Whose faces", listOf("female" to "Female", "male" to "Male", "trans" to "Trans", "unknown" to "Unknown")),
                ), onSaved = { load.reload(true) })
            }
        }
    }
}

// ------------------------------------------------------------------ maintenance
@Composable
private fun MaintenanceTab() {
    val app = LocalApp.current
    val s = app.session
    Scroll {
        if (s.can("settings.manage")) ActionPanel("Sync from the details files", "Reads every video's details file into the library again.", null, listOf("Sync now" to ("/api/settings/sync-metadata" to null)))
        if (s.can("maintenance.run")) ActionPanel("Sync with PMVHaven", "Tags, performers, music, ratings and stats from the site; removed videos are marked 💀.", "/api/library/site-sync",
            listOf("Preview" to ("/api/library/site-sync" to jo("dry_run" to true)), "Sync" to ("/api/library/site-sync" to jo("dry_run" to false))))
        if (s.can("videos.maintain")) ActionPanel("Repair everything", "Missing thumbnails, previews and details, for every video.", null, listOf("Repair all" to ("/api/settings/repair" to jo("max_concurrent" to 1))))
        if (s.can("maintenance.run")) {
            ActionPanel("Seekbar previews", "A picture for every moment of the video.", "/api/maintenance/storyboards", listOf("Make the missing ones" to ("/api/maintenance/storyboards" to null)))
            ActionPanel("Video frames", "The row of frames under the player.", "/api/maintenance/frames", listOf("Make the missing ones" to ("/api/maintenance/frames" to null)))
            ActionPanel("Shared scenes", "Videos that use the same footage.", "/api/maintenance/shared-scenes", listOf("Find now" to ("/api/maintenance/shared-scenes" to null)))
            ActionPanel("Details in the video files", "Title, performers, tags... written into the files.", "/api/maintenance/embed", listOf("Write them" to ("/api/maintenance/embed" to null)))
            ActionPanel("Thumbnails", "WebP takes about a third of a JPEG's space.", "/api/maintenance/thumbnails", listOf("Convert to WebP" to ("/api/maintenance/thumbnails" to null)))
            ActionPanel("File names", "Renames the videos to the naming pattern (Server Settings → Download).", "/api/maintenance/naming", listOf("Rename to the pattern" to ("/api/maintenance/naming" to null)))
            ActionPanel("Check video files", "Finds missing, empty or damaged files; finds moved ones again.", "/api/maintenance/file-check",
                listOf("Quick check" to ("/api/maintenance/file-check" to jo("thorough" to false)), "Thorough check" to ("/api/maintenance/file-check" to jo("thorough" to true)), "Technical details" to ("/api/maintenance/tech-check" to null)))
            UntrackedPanel()
        }
        if (s.can("maintenance.run") || s.can("videos.edit")) ActionPanel("PMVStash", "Matching videos with PMVStash scenes.", "/api/maintenance/scenes",
            listOf("Match now" to ("/api/maintenance/scenes/match" to jo("again" to false)), "Look again" to ("/api/maintenance/scenes/match" to jo("again" to true))))
        if (s.can("performers.manage")) ActionPanel("Performers", "Matching names with ThePornDB, FansDB, StashDB and PMVStash.", "/api/performers/overview",
            listOf("Match now" to ("/api/performers/match-now" to null), "Convert photos to WebP" to ("/api/performers/photos/convert" to null)))
    }
}

/** A maintenance job: what it says now (GET status, shown readably), and its buttons (POST). */
@Composable
private fun ActionPanel(title: String, help: String, statusPath: String?, actions: List<Pair<String, Pair<String, JSONObject?>>>) {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var open by remember { mutableStateOf(false) }
    val status = rememberLoad("st:$title", open) { if (statusPath != null && open) app.api.get(statusPath) else JSONObject() }
    Panel(title, subtitle = help) {
        Column {
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                actions.forEach { (label, call) ->
                    GhostButton(label) { entry.task(context, "Started — see Tasks") { app.api.post(call.first, call.second); if (open) status.reload(true) } }
                }
                if (statusPath != null) TextButton(onClick = { open = !open }) { Text(if (open) "Hide details" else "Details") }
            }
            if (open) status.data?.let { JsonView(it, maxItems = 15) }
        }
    }
}

@Composable
private fun UntrackedPanel() {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    var open by remember { mutableStateOf(false) }
    val load = rememberLoad("untracked", open) { if (open) app.api.get("/api/maintenance/untracked-files") else JSONObject() }
    Panel("Untracked files", subtitle = "Files in the app's folders the library doesn't know: delete them, or add videos back.") {
        Column {
            TextButton(onClick = { open = !open }) { Text(if (open) "Hide" else "Look for them") }
            if (open) {
                val d = load.data
                if (d == null || load.loading) Loading(Modifier.fillMaxWidth().padding(8.dp))
                else {
                    val files = d.objs("files").ifEmpty { d.objs("items") }
                    if (files.isEmpty()) Hint("None.")
                    files.take(200).forEach { f ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) { Text(f.str("path").substringAfterLast('/').substringAfterLast('\\'), fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis); Hint(listOf(f.str("location"), Fmt.bytes(f.num("size"))).filter { it.isNotEmpty() }.joinToString(" · ")) }
                            if (f.str("kind") == "video") TextButton(onClick = { entry.task(context, "Adding — see Tasks") { app.api.post("/api/maintenance/untracked-files/add", jo("paths" to listOf(f.str("path")))) } }) { Text("Add") }
                            TextButton(onClick = { entry.task(context, "Deleted") { app.api.post("/api/maintenance/untracked-files/delete", jo("paths" to listOf(f.str("path")))); load.reload(true) } }) { Text("Delete", color = MaterialTheme.colorScheme.error) }
                        }
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ scheduler
private val WEEKDAYS = listOf("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

private fun describeSchedule(mode: String, c: JSONObject?): String {
    c ?: return ""
    if (mode == "advanced") return "cron " + c.str("expression")
    val times = c.strs("times").ifEmpty { listOfNotNull(c.str("time").takeIf { it.isNotEmpty() }) }.joinToString(", ")
    return when (c.str("kind")) {
        "daily" -> "Every day at $times"
        "weekly" -> c.strs("days").joinToString(", ") { it.take(3).replaceFirstChar { ch -> ch.uppercase() } } + " at $times"
        "monthly" -> "Days " + c.optJSONArray("days_of_month")?.let { a -> (0 until a.length()).joinToString(", ") { a.opt(it).toString() } } + " at $times"
        "interval_hours" -> "Every ${c.int("hours")} hours" + (c.obj("window")?.let { w -> " between ${w.str("start")} and ${w.str("end")}" } ?: "")
        "once" -> "Once, " + c.str("at").replace('T', ' ')
        else -> c.toString()
    }
}

@Composable
private fun SchedulerTab() {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val load = rememberLoad("jobs") { com.pmvnexus.app.jo("jobs" to app.api.getArray("/api/scheduler/jobs")) }
    OnLive { load.reload(true) }
    var edit by remember { mutableStateOf<JSONObject?>(null) }
    var history by remember { mutableStateOf<JSONObject?>(null) }
    var making by remember { mutableStateOf(false) }
    LoadView(load) { d ->
        val jobs = d.objs("jobs").ifEmpty { d.objs("items") }
        LazyColumn(contentPadding = ListPadding, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            item { Row { TextButton(onClick = { making = true }) { Icon(Ic.Plus, null, Modifier.size(16.dp)); Text("  New job") } } }
            items(jobs, key = { it.str("id") }) { j ->
                Panel(j.str("name"), subtitle = describeSchedule(j.str("schedule_mode"), j.obj("schedule_config")), actions = {
                    Switch(checked = j.bool("enabled"), onCheckedChange = { on -> entry.task(context) { app.api.patch("/api/scheduler/jobs/${Api.enc(j.str("id"))}", jo("enabled" to on)); load.reload(true) } })
                }) {
                    Column {
                        Hint(listOfNotNull(j.num("next_run_at")?.let { "next " + Fmt.dateTime(it) }, j.num("last_run_at")?.let { "last " + Fmt.ago(it) + " · " + j.str("last_run_status") }).joinToString(" · "))
                        Row {
                            TextButton(onClick = { entry.task(context, "Started — see Tasks") { app.api.post("/api/scheduler/jobs/${Api.enc(j.str("id"))}/run-now"); load.reload(true) } }) { Text("Run now") }
                            TextButton(onClick = { edit = j }) { Text("When") }
                            TextButton(onClick = { history = j }) { Text("History") }
                            if (j.str("system_key").isEmpty()) TextButton(onClick = { entry.task(context, "Deleted") { app.api.delete("/api/scheduler/jobs/${Api.enc(j.str("id"))}"); load.reload(true) } }) { Text("Delete", color = MaterialTheme.colorScheme.error) }
                        }
                    }
                }
            }
        }
    }
    edit?.let { j -> ScheduleDialog(j.str("schedule_mode"), j.obj("schedule_config") ?: JSONObject(), onDismiss = { edit = null }) { mode, cfg ->
        entry.task(context, "Saved") { app.api.patch("/api/scheduler/jobs/${Api.enc(j.str("id"))}", jo("schedule_mode" to mode, "schedule_config" to cfg)); edit = null; load.reload(true) }
    } }
    history?.let { j ->
        val runs = rememberLoad("runs:" + j.str("id")) { com.pmvnexus.app.jo("runs" to app.api.getArray("/api/scheduler/jobs/${Api.enc(j.str("id"))}/runs")) }
        AlertDialog(onDismissRequest = { history = null }, title = { Text(j.str("name")) },
            text = { Column(Modifier.verticalScroll(rememberScrollState())) { runs.data?.let { r -> (r.objs("runs").ifEmpty { r.objs("items") }).forEach { run ->
                Text("${Fmt.dateTime(run.num("started_at"))} · ${run.str("status")} · ${run.str("trigger")}", style = MaterialTheme.typography.bodySmall)
                if (run.str("summary").isNotEmpty() || run.str("error").isNotEmpty()) Hint(run.str("summary").ifEmpty { run.str("error") })
            } } ?: Loading(Modifier.fillMaxWidth()) } },
            confirmButton = { TextButton(onClick = { history = null }) { Text("Close") } })
    }
    if (making) {
        val types = rememberLoad("jobTypes") { com.pmvnexus.app.jo("types" to app.api.getArray("/api/scheduler/job-types")) }
        var type by remember { mutableStateOf("") }
        var name by remember { mutableStateOf("") }
        val list = types.data?.objs("types").orEmpty()
        AlertDialog(onDismissRequest = { making = false }, title = { Text("New job") },
            text = {
                Column {
                    ChoiceRow("What", type, list.filter { it.str("job_type") != "backup" }.map { it.str("job_type") to it.str("label") }) { type = it; if (name.isEmpty()) name = list.firstOrNull { t -> t.str("job_type") == it }?.str("label").orEmpty() }
                    Field(name, { name = it }, "Name")
                    Hint("It starts every day at 03:00; change when afterwards.")
                }
            },
            confirmButton = { TextButton(enabled = type.isNotEmpty() && name.isNotBlank(), onClick = {
                entry.task(context, "Job made") { app.api.post("/api/scheduler/jobs", jo("job_type" to type, "name" to name.trim(), "enabled" to true, "schedule_mode" to "simple", "schedule_config" to jo("kind" to "daily", "times" to listOf("03:00")), "job_config" to jo())); making = false; load.reload(true) }
            }) { Text("Make") } },
            dismissButton = { TextButton(onClick = { making = false }) { Text("Cancel") } })
    }
}

@Composable
private fun ScheduleDialog(mode: String, config: JSONObject, onDismiss: () -> Unit, onSave: (String, JSONObject) -> Unit) {
    var kind by remember { mutableStateOf(if (mode == "advanced") "advanced" else config.str("kind", "daily")) }
    var times by remember { mutableStateOf(config.strs("times").ifEmpty { listOf(config.str("time", "03:00")) }.joinToString(", ")) }
    var days by remember { mutableStateOf(config.strs("days")) }
    var dom by remember { mutableStateOf(config.optJSONArray("days_of_month")?.let { a -> (0 until a.length()).joinToString(", ") { a.opt(it).toString() } } ?: "1") }
    var hours by remember { mutableStateOf(config.int("hours", 6).toString()) }
    var at by remember { mutableStateOf(config.str("at")) }
    var cron by remember { mutableStateOf(config.str("expression", "0 3 * * *")) }
    var pickDays by remember { mutableStateOf(false) }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("When it runs") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                ChoiceRow("How often", kind, listOf("daily" to "Every day", "weekly" to "On days of the week", "monthly" to "On days of the month", "interval_hours" to "Every few hours", "once" to "One time", "advanced" to "Cron")) { kind = it }
                when (kind) {
                    "daily", "weekly", "monthly" -> {
                        Field(times, { times = it }, "Times (HH:MM, comma between)")
                        if (kind == "weekly") ChoiceLikeRow("Days", days.joinToString(", ").ifEmpty { "Pick" }) { pickDays = true }
                        if (kind == "monthly") Field(dom, { dom = it }, "Days of the month (comma between)", modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                    }
                    "interval_hours" -> Field(hours, { hours = it.filter { c -> c.isDigit() } }, "Every N hours")
                    "once" -> Field(at, { at = it }, "At (YYYY-MM-DDTHH:MM)")
                    else -> Field(cron, { cron = it }, "Cron expression")
                }
            }
        },
        confirmButton = { TextButton(onClick = {
            val t = times.split(",").map { it.trim() }.filter { it.isNotEmpty() }
            val cfg = when (kind) {
                "daily" -> jo("kind" to "daily", "times" to t)
                "weekly" -> jo("kind" to "weekly", "days" to days.ifEmpty { listOf("monday") }, "times" to t)
                "monthly" -> jo("kind" to "monthly", "days_of_month" to dom.split(",").mapNotNull { it.trim().toIntOrNull() }, "times" to t)
                "interval_hours" -> jo("kind" to "interval_hours", "hours" to (hours.toIntOrNull() ?: 6))
                "once" -> jo("kind" to "once", "at" to at.trim())
                else -> jo("expression" to cron.trim())
            }
            if (config.has("skip_dates") && kind != "advanced") cfg.put("skip_dates", config.optJSONArray("skip_dates"))
            onSave(if (kind == "advanced") "advanced" else "simple", cfg)
        }) { Text("Save") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } })
    if (pickDays) OrderPickDialog("Days", WEEKDAYS.map { it to it.replaceFirstChar { c -> c.uppercase() } }, days, 7, ordered = false, onDismiss = { pickDays = false }) { days = it }
}

// ------------------------------------------------------------------ backups
@Composable
private fun BackupsTab() {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val load = rememberLoad("backups") { app.api.get("/api/backups") }
    OnLive { load.reload(true) }
    var making by remember { mutableStateOf(false) }
    var restoreName by remember { mutableStateOf("") }
    var pw by remember { mutableStateOf(false) }
    LoadView(load) { d ->
        Scroll {
            Panel("Backups", subtitle = d.str("dir"), actions = { TextButton(onClick = { making = true }) { Text("Back up now") } }) {
                Column {
                    d.obj("pending_restore")?.let { p -> Pill("A restore is waiting for the next start: " + p.str("name"), MaterialTheme.colorScheme.tertiary)
                        TextButton(onClick = { entry.task(context, "Cancelled") { app.api.delete("/api/backups-restore"); load.reload(true) } }) { Text("Cancel the restore") } }
                    val list = d.objs("backups")
                    if (list.isEmpty()) Hint("No backups yet.")
                    list.forEach { b ->
                        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 4.dp)) {
                            Column(Modifier.weight(1f)) {
                                Text(b.str("name"), style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Hint(listOfNotNull(Fmt.dateTime(b.num("created_at")), Fmt.bytes(b.num("size_bytes")), if (b.bool("encrypted")) "🔒" else null, if (b.int("parts") > 0) "${b.int("parts")} parts" else null).joinToString(" · "))
                            }
                            OverflowMenu(listOf(
                                MenuItem("Test it", Ic.Check) { entry.task(context) { val r = app.api.post("/api/backups/${Api.enc(b.str("name"))}/test"); context.toast(if (r.bool("ok")) "It's fine" else r.str("message").ifEmpty { "Problems found" }, long = true) } },
                                MenuItem("Restore it…", Ic.Repeat) { restoreName = b.str("name") },
                                MenuItem("Delete", Ic.Trash, danger = true) { entry.task(context, "Deleted") { app.api.delete("/api/backups/${Api.enc(b.str("name"))}"); load.reload(true) } },
                            ))
                        }
                    }
                }
            }
            SettingsSection("Settings", jo("split_gb" to d.dbl("split_gb"), "installer_backup" to d.bool("installer_backup"), "installer_keep_days" to d.int("installer_keep_days")),
                "/api/backups/settings", listOf(F.Num("split_gb", "Split into parts of (0 = one file)", "", 0.0, 50.0, decimals = true, unit = "GB"),
                    F.Bool("installer_backup", "Setup and the install scripts back up first"), F.Num("installer_keep_days", "Keep those for", "", 1.0, 3650.0, unit = "days")), onSaved = { load.reload(true) })
            Panel("Password", subtitle = if (d.bool("password_set")) "Backups are password-protected (AES-256)." else "Backups aren't protected.") {
                TextButton(onClick = { pw = true }) { Text(if (d.bool("password_set")) "Change or remove" else "Set a password") }
            }
        }
    }
    if (making) {
        var cache by remember { mutableStateOf(false) }
        var secrets by remember { mutableStateOf(false) }
        AlertDialog(onDismissRequest = { making = false }, title = { Text("Back up now") },
            text = { Column {
                Hint("The library database and settings, always.")
                SwitchRow("Thumbnails, previews and details too", cache) { cache = it }
                SwitchRow("Credentials too (needs a password)", secrets) { secrets = it }
            } },
            confirmButton = { TextButton(onClick = { entry.task(context, "Backing up — see Tasks") { app.api.post("/api/backups", jo("include_cache" to cache, "include_secrets" to secrets)); making = false; load.reload(true) } }) { Text("Back up") } },
            dismissButton = { TextButton(onClick = { making = false }) { Text("Cancel") } })
    }
    if (restoreName.isNotEmpty()) ConfirmDialog("Restore $restoreName?", "It's put back at the next start of the app; what's there now is backed up first.", confirm = "Restore", danger = true,
        onDismiss = { restoreName = "" }) { val n = restoreName; entry.task(context, "Restores at the next start") { app.api.post("/api/backups/${Api.enc(n)}/restore"); load.reload(true) } }
    if (pw) TextInputDialog("Backup password (empty = none)", confirm = "Save", onDismiss = { pw = false }) { p ->
        entry.task(context, "Saved") { app.api.put("/api/backups-password", jo("password" to p.ifEmpty { null })); load.reload(true) }
    }
}

// ------------------------------------------------------------------ monitoring, stats, logs, tools
@Composable
private fun LiveJsonTab(paths: List<String>, every: Long) {
    val app = LocalApp.current
    val load = rememberLoad("live:" + paths.joinToString()) { val o = JSONObject(); paths.forEach { p -> o.put(p.substringAfterLast('/'), runCatching { app.api.get(p) }.getOrElse { jo("error" to errorText(it)) }) }; o }
    LaunchedEffect(Unit) { while (true) { delay(every); load.reload(true) } }
    LoadView(load) { d -> Scroll { d.keys().forEach { k -> Panel(readableKey(k)) { JsonView(d.opt(k)) } } } }
}

@Composable
private fun StatsTab() {
    val app = LocalApp.current
    var range by keepState("range") { "30d" }
    val live = rememberLoad("statsLive") { app.api.get("/api/stats/live") }
    val history = rememberLoad("statsHist", range) { app.api.get("/api/stats/history", "range" to range) }
    Scroll {
        Segments(listOf("7d" to "7 days", "30d" to "30 days", "90d" to "90 days", "1y" to "A year", "all" to "All"), range) { range = it }
        live.data?.let { d -> Panel("The library now") { JsonView(d) } } ?: Loading(Modifier.fillMaxWidth())
        history.data?.let { d -> Panel("Over time") { JsonView(d, maxItems = 20) } }
    }
}

@Composable
private fun LogsTab() {
    val app = LocalApp.current
    var level by keepState("level") { "INFO" }
    var q by keepState("q") { "" }
    var kind by keepState("kind") { "" }
    var search by keepState("search") { "" }
    val load = rememberLoad("logs", level, search, kind) { app.api.get("/api/admin/logs", "min_level" to level, "q" to search.ifEmpty { null }, "kind" to kind.ifEmpty { null }, "limit" to 200) }
    var more by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    val entry = LocalEntry.current
    val context = LocalContext.current
    Column {
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("DEBUG", "INFO", "WARNING", "ERROR").forEach { l -> Chip(l.lowercase().replaceFirstChar { it.uppercase() }, color = MaterialTheme.colorScheme.primary, selected = level == l) { level = l; more = emptyList() } }
            listOf("" to "Everything", "action" to "By people", "system" to "System").forEach { (k, l) -> Chip(l, selected = kind == k) { kind = k; more = emptyList() } }
        }
        Field(q, { q = it }, "Search the log", modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp), onDone = { search = q.trim(); more = emptyList() })
        LoadView(load) { d ->
            val rows = d.objs("items") + more
            LazyColumn(contentPadding = ListPadding) {
                items(rows.size) { i ->
                    val r = rows[i]
                    val color = when (r.str("level")) { "ERROR", "CRITICAL" -> MaterialTheme.colorScheme.error; "WARNING" -> androidx.compose.ui.graphics.Color(0xFFF59E0B); else -> MaterialTheme.colorScheme.onSurfaceVariant }
                    Column(Modifier.padding(vertical = 4.dp)) {
                        Text(listOf(Fmt.dateTime(r.num("ts")), r.str("level"), r.str("user"), r.str("source")).filter { it.isNotEmpty() }.joinToString(" · "), style = MaterialTheme.typography.labelSmall, color = color)
                        Text(r.str("message"), style = MaterialTheme.typography.bodySmall)
                        if (r.str("detail").isNotEmpty()) Text(r.str("detail").take(600), fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                if (d.bool("has_more")) item {
                    TextButton(onClick = {
                        val last = rows.lastOrNull()?.int("id") ?: return@TextButton
                        entry.task(context) { more = more + app.api.get("/api/admin/logs", "min_level" to level, "q" to search.ifEmpty { null }, "kind" to kind.ifEmpty { null }, "limit" to 200, "before_id" to last).objs("items") }
                    }) { Text("Older") }
                }
            }
        }
    }
}

@Composable
private fun ToolsTab() {
    val app = LocalApp.current
    val entry = LocalEntry.current
    val context = LocalContext.current
    val tools = rememberLoad("tools") { app.api.get("/api/system/tools") }
    val info = rememberLoad("sysinfo") { app.api.get("/api/system/info") }
    Scroll {
        Panel("Updates", actions = { TextButton(onClick = { entry.task(context) { val r = app.api.post("/api/system/check-update"); context.toast(if (r.bool("update_available")) "A new version: " + r.str("latest") else "This is the newest version", long = true); info.reload(true) } }) { Text("Check now") } }) {
            info.data?.let { JsonView(it, skip = setOf("upgrades")) } ?: Loading(Modifier.fillMaxWidth())
        }
        Panel("Tools on the server") { tools.data?.let { JsonView(it) } ?: Loading(Modifier.fillMaxWidth()) }
        info.data?.optJSONArray("upgrades")?.let { u -> Panel("Upgrades this library went through") { JsonView(u) } }
    }
}

/** Unused: a row helper. */
@Composable
private fun Unused0() = Row { Text(JSONObject().copy().toString()) }
