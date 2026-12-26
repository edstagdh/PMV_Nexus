package com.pmvnexus.app

import android.app.Application
import coil.ImageLoader
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob

class NexusApp : Application() {
    lateinit var prefs: Prefs
        private set
    lateinit var api: Api
        private set
    lateinit var downloads: Downloads
        private set

    /** Work that must finish after a screen closes (the player's last "where you were"). */
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

    /** Thumbnails load with the session cookie (the server's pictures need you signed in). */
    val imageLoader: ImageLoader by lazy {
        ImageLoader.Builder(this).okHttpClient(api.client).crossfade(true).build()
    }

    override fun onCreate() {
        super.onCreate()
        prefs = Prefs(this)
        api = Api(prefs)
        downloads = Downloads(this, api)
    }
}
