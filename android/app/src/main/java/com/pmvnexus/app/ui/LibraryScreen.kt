package com.pmvnexus.app.ui

import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.pmvnexus.app.ApiException
import com.pmvnexus.app.NexusApp
import com.pmvnexus.app.R
import com.pmvnexus.app.Saved
import com.pmvnexus.app.SavedProgress
import com.pmvnexus.app.SavedState
import com.pmvnexus.app.VideoItem
import kotlinx.coroutines.delay
import java.io.File

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LibraryScreen(app: NexusApp, session: Int, onPlay: (PlayItem) -> Unit, onSettings: () -> Unit, onSignIn: () -> Unit) {
    val context = LocalContext.current
    val tv = remember { isTv(context) }
    var tab by rememberSaveable { mutableIntStateOf(if (app.prefs.signedIn) 0 else 1) }
    val videos = remember { mutableStateListOf<VideoItem>() }
    var query by rememberSaveable { mutableStateOf("") }
    var searched by remember { mutableStateOf("") }
    var page by remember { mutableIntStateOf(0) }
    var pages by remember { mutableIntStateOf(1) }
    var total by remember { mutableIntStateOf(0) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var signedOut by remember { mutableStateOf(!app.prefs.signedIn) }
    var reload by remember { mutableIntStateOf(0) }
    val grid = rememberLazyGridState()

    suspend fun loadPage(next: Int) {
        if (loading) return
        loading = true
        error = ""
        try {
            val r = app.api.library(next, searched)
            if (next == 1) videos.clear()
            videos.addAll(r.items.filter { v -> videos.none { it.id == v.id } })
            page = r.page
            pages = r.totalPages
            total = r.total
            signedOut = false
        } catch (e: ApiException) {
            if (e.status == 401) signedOut = true
            error = e.message ?: "The server didn't answer"
        } catch (e: Exception) {
            error = "Couldn't reach the server (${e.message ?: e.javaClass.simpleName}) — your downloads still play"
        } finally {
            loading = false
        }
    }

    LaunchedEffect(session, searched, reload) {
        if (app.prefs.signedIn) {
            page = 0
            loadPage(1)
        }
    }
    // the next page when the end of the list comes into view
    val nearEnd by remember { derivedStateOf { grid.layoutInfo.visibleItemsInfo.lastOrNull()?.index?.let { it >= videos.size - 12 } ?: false } }
    LaunchedEffect(nearEnd, page) {
        if (nearEnd && tab == 0 && page in 1 until pages && !loading) loadPage(page + 1)
    }
    // downloads in progress: their bars move
    var tick by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) { while (true) { delay(1500); tick++ } }

    fun play(v: VideoItem) {
        val saved = app.downloads.find(v.id)
        val local = saved != null && app.downloads.playable(saved)
        val serverStart = (v.watchPos * 1000).toLong().takeIf { v.watchedShare < 0.95f } ?: 0L
        val start = maxOf(app.prefs.position(v.id), serverStart)
        onPlay(PlayItem(v.id, v.title, if (local) File(saved!!.file).toURI().toString() else app.api.streamUrl(v.id), !local, start))
    }

    fun download(v: VideoItem) {
        try {
            app.downloads.start(v)
            Toast.makeText(context, "Downloading “${v.title}” — see the notifications", Toast.LENGTH_SHORT).show()
        } catch (e: Exception) {
            Toast.makeText(context, e.message ?: "Couldn't start the download", Toast.LENGTH_LONG).show()
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("PMV Nexus") },
                actions = {
                    if (tab == 0 && !signedOut) IconButton(onClick = { reload++ }) { Icon(Icons.Filled.Refresh, contentDescription = "Refresh") }
                    IconButton(onClick = onSettings) { Icon(Icons.Filled.Settings, contentDescription = "Settings") }
                },
            )
        },
    ) { inner ->
        Column(Modifier.padding(inner).fillMaxSize()) {
            TabRow(selectedTabIndex = tab) {
                Tab(selected = tab == 0, onClick = { tab = 0 }, text = { Text(if (total > 0) "Library ($total)" else "Library") })
                Tab(selected = tab == 1, onClick = { tab = 1 }, text = { Text("Downloaded (${app.downloads.items.size})") })
            }
            val columns = if (tv) GridCells.Adaptive(240.dp) else GridCells.Adaptive(170.dp)
            if (tab == 0) {
                if (signedOut) {
                    Column(Modifier.fillMaxWidth().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                        Text("You're signed out of the server.", style = MaterialTheme.typography.bodyLarge)
                        Button(onClick = onSignIn, modifier = Modifier.padding(top = 12.dp)) { Text("Sign in") }
                    }
                } else {
                    OutlinedTextField(
                        value = query, onValueChange = { query = it }, singleLine = true,
                        leadingIcon = { Icon(Icons.Filled.Search, contentDescription = null) },
                        placeholder = { Text("Search titles, performers, tags…") },
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                        keyboardActions = KeyboardActions(onSearch = { searched = query.trim() }),
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
                    )
                    if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(horizontal = 16.dp))
                    if (videos.isEmpty() && loading) {
                        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
                    } else if (videos.isEmpty() && error.isEmpty()) {
                        Text(if (searched.isNotEmpty()) "Nothing found for “$searched”." else "No videos yet.", modifier = Modifier.padding(24.dp))
                    }
                    LazyVerticalGrid(
                        columns = columns, state = grid, contentPadding = PaddingValues(12.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp), verticalArrangement = Arrangement.spacedBy(12.dp),
                        modifier = Modifier.fillMaxSize(),
                    ) {
                        items(videos, key = { it.id }) { v ->
                            val saved = app.downloads.find(v.id)
                            VideoCard(
                                app = app, video = v, thumbUrl = app.api.thumbnailUrl(v), localThumb = null,
                                progress = saved?.let { tick.let { _ -> app.downloads.progress(it) } },
                                onPlay = { play(v) },
                                onDownload = if (saved == null) ({ download(v) }) else null,
                                onDelete = null,
                            )
                        }
                    }
                }
            } else {
                val list = app.downloads.items
                if (list.isEmpty()) {
                    Text("Nothing downloaded yet. On the Library tab, the download button on a video keeps it on this device, to watch without a connection.",
                        modifier = Modifier.padding(24.dp))
                }
                LazyVerticalGrid(
                    columns = columns, contentPadding = PaddingValues(12.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp), verticalArrangement = Arrangement.spacedBy(12.dp),
                    modifier = Modifier.fillMaxSize(),
                ) {
                    items(list, key = { it.video.id }) { s: Saved ->
                        val progress = tick.let { _ -> app.downloads.progress(s) }
                        VideoCard(
                            app = app, video = s.video, thumbUrl = null, localThumb = s.thumb.ifEmpty { null },
                            progress = progress,
                            onPlay = {
                                if (progress.state == SavedState.DONE) play(s.video)
                                else Toast.makeText(context, "Not downloaded yet", Toast.LENGTH_SHORT).show()
                            },
                            onDownload = null,
                            onDelete = { app.downloads.remove(s.video.id) },
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun VideoCard(
    app: NexusApp,
    video: VideoItem,
    thumbUrl: String?,
    localThumb: String?,
    progress: SavedProgress?,
    onPlay: () -> Unit,
    onDownload: (() -> Unit)?,
    onDelete: (() -> Unit)?,
) {
    var focused by remember { mutableStateOf(false) }
    Card(
        onClick = onPlay,
        modifier = Modifier.fillMaxWidth().onFocusChanged { focused = it.isFocused },
        border = if (focused) BorderStroke(3.dp, MaterialTheme.colorScheme.primary) else null,
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Box(Modifier.fillMaxWidth().aspectRatio(16f / 9f).background(Color.Black)) {
            val model: Any? = localThumb?.let { File(it) } ?: thumbUrl
            if (model != null) {
                AsyncImage(model = model, contentDescription = null, imageLoader = app.imageLoader,
                    contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            }
            if (video.duration.isNotBlank()) {
                Text(video.duration, style = MaterialTheme.typography.labelSmall, color = Color.White,
                    modifier = Modifier.align(Alignment.BottomEnd).padding(6.dp).background(Color(0xAA000000)).padding(horizontal = 4.dp))
            }
            if (video.watchedShare > 0f) {
                Box(Modifier.align(Alignment.BottomStart).fillMaxWidth(video.watchedShare).height(3.dp).background(MaterialTheme.colorScheme.primary))
            }
        }
        Column(Modifier.padding(horizontal = 10.dp, vertical = 8.dp)) {
            Text(video.title, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
            val sub = listOf(video.creator, video.performers.take(2).joinToString(", ")).filter { it.isNotBlank() }.joinToString(" · ")
            if (sub.isNotEmpty()) {
                Text(sub, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            if (progress != null || onDownload != null || onDelete != null) {
                Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.weight(1f)) {
                        if (progress != null) {
                            when (progress.state) {
                                SavedState.RUNNING -> LinearProgressIndicator(progress = { progress.share }, modifier = Modifier.fillMaxWidth())
                                SavedState.DONE -> Text("On this device", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
                                SavedState.FAILED -> Text("Download failed", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.error)
                            }
                        }
                    }
                    if (onDownload != null) {
                        IconButton(onClick = onDownload, modifier = Modifier.size(40.dp)) {
                            Icon(painterResource(R.drawable.ic_download), contentDescription = "Download")
                        }
                    }
                    if (onDelete != null) {
                        IconButton(onClick = onDelete, modifier = Modifier.size(40.dp)) {
                            Icon(Icons.Filled.Delete, contentDescription = "Delete from this device")
                        }
                    }
                }
            }
        }
    }
}
