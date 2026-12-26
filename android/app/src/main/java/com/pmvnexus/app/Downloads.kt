package com.pmvnexus.app

import android.app.DownloadManager
import android.content.Context
import android.net.Uri
import android.os.Handler
import android.os.Looper
import androidx.compose.runtime.mutableStateListOf
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import kotlin.concurrent.thread

/** A video kept on this device for watching without a connection. */
data class Saved(val video: VideoItem, val downloadId: Long, val file: String, val thumb: String, val addedAt: Long)

enum class SavedState { RUNNING, DONE, FAILED }

data class SavedProgress(val state: SavedState, val done: Long, val total: Long) {
    val share: Float get() = if (total > 0) (done.toFloat() / total).coerceIn(0f, 1f) else 0f
}

/**
 * Offline videos: downloaded by Android's download manager (it carries on when the app is closed and
 * shows its progress in the notifications) into the app's own folder, which other apps can't open.
 * The list (with each video's details and thumbnail) is kept in the app's private storage.
 */
class Downloads(private val context: Context, private val api: Api) {
    private val manager: DownloadManager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
    private val indexFile = File(context.filesDir, "downloads.json")
    private val thumbDir = File(context.filesDir, "thumbs")
    private val main = Handler(Looper.getMainLooper())
    val items = mutableStateListOf<Saved>()

    init {
        thumbDir.mkdirs()
        load()
    }

    fun find(id: String): Saved? = items.firstOrNull { it.video.id == id }

    fun start(video: VideoItem) {
        if (find(video.id) != null) return
        val folder = context.getExternalFilesDir("videos") ?: throw IOException("This device has no room for downloads")
        val name = "${video.id}.video"
        File(folder, name).delete()
        val url = api.streamUrl(video.id)
        val request = DownloadManager.Request(Uri.parse(url))
            .addRequestHeader("Cookie", api.cookies.header(url))
            .setTitle(video.title)
            .setDescription(context.getString(R.string.app_name))
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setDestinationInExternalFilesDir(context, "videos", name)
            .setAllowedOverMetered(true)
            .setAllowedOverRoaming(false)
        val downloadId = manager.enqueue(request)
        items.add(0, Saved(video, downloadId, File(folder, name).absolutePath, "", System.currentTimeMillis()))
        save()
        val thumbUrl = api.thumbnailUrl(video)
        thread(name = "thumb-${video.id}") {
            val bytes = api.fetchBytes(thumbUrl) ?: return@thread
            val file = File(thumbDir, "${video.id}.img")
            runCatching { file.writeBytes(bytes) }.onSuccess {
                main.post {
                    val i = items.indexOfFirst { it.video.id == video.id }
                    if (i >= 0) {
                        items[i] = items[i].copy(thumb = file.absolutePath)
                        save()
                    }
                }
            }
        }
    }

    fun progress(saved: Saved): SavedProgress {
        val cursor = runCatching { manager.query(DownloadManager.Query().setFilterById(saved.downloadId)) }.getOrNull()
        cursor?.use { c ->
            if (c.moveToFirst()) {
                val status = c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
                val done = c.getLong(c.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR))
                val total = c.getLong(c.getColumnIndexOrThrow(DownloadManager.COLUMN_TOTAL_SIZE_BYTES))
                val state = when (status) {
                    DownloadManager.STATUS_SUCCESSFUL -> SavedState.DONE
                    DownloadManager.STATUS_FAILED -> SavedState.FAILED
                    else -> SavedState.RUNNING
                }
                return SavedProgress(state, done, total)
            }
        }
        // the download manager forgot it (cleared): the file decides
        val f = File(saved.file)
        return if (f.isFile && f.length() > 0) SavedProgress(SavedState.DONE, f.length(), f.length())
        else SavedProgress(SavedState.FAILED, 0, 0)
    }

    fun playable(saved: Saved): Boolean = progress(saved).state == SavedState.DONE && File(saved.file).isFile

    fun remove(id: String) {
        val saved = find(id) ?: return
        runCatching { manager.remove(saved.downloadId) }
        File(saved.file).delete()
        if (saved.thumb.isNotEmpty()) File(saved.thumb).delete()
        items.remove(saved)
        save()
    }

    fun removeAll() {
        for (id in items.map { it.video.id }) remove(id)
    }

    private fun load() {
        val arr = runCatching { JSONArray(indexFile.readText()) }.getOrNull() ?: return
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            val video = o.optJSONObject("video")?.let { VideoItem.fromJson(it) } ?: continue
            items.add(Saved(video, o.optLong("downloadId", -1L), o.optString("file"), o.optString("thumb"), o.optLong("addedAt")))
        }
    }

    private fun save() {
        val arr = JSONArray()
        for (s in items) {
            arr.put(JSONObject().put("video", s.video.toJson()).put("downloadId", s.downloadId)
                .put("file", s.file).put("thumb", s.thumb).put("addedAt", s.addedAt))
        }
        val tmp = File(indexFile.path + ".part")
        tmp.writeText(arr.toString())
        if (!tmp.renameTo(indexFile)) {
            indexFile.writeText(arr.toString())
            tmp.delete()
        }
    }
}
