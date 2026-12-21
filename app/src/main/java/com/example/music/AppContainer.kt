package com.example.music

import android.content.Context
import com.example.music.data.download.DownloadManager
import com.example.music.data.library.LibraryRepository
import com.example.music.data.local.MusicScanner
import com.example.music.data.local.SafStorage
import com.example.music.data.preferences.AppPreferences
import com.example.music.data.remote.NetworkMonitor
import com.example.music.data.remote.ServerClient
import com.example.music.data.update.AppUpdateManager
import com.example.music.domain.art.SidecarArtSync
import com.example.music.domain.art.TrackArtRepository
import com.example.music.domain.recommendation.RecommendationEngine
import com.example.music.player.PlaybackController
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json

class AppContainer(context: Context) {
    private val appContext = context.applicationContext

    val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
        isLenient = true
    }

    val preferences = AppPreferences(appContext, json)
    val scanner = MusicScanner(appContext)
    val safStorage = SafStorage(appContext)
    private val accountScope = kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.SupervisorJob() + kotlinx.coroutines.Dispatchers.IO)
    val serverClient = ServerClient(json, onLibrary = { token, files ->
        accountScope.launch { preferences.rememberAccess(token, files.map { it.path }) }
    }) { preferences.apiToken }
    val sidecarArtSync = SidecarArtSync(appContext, preferences, safStorage, serverClient)
    val trackArtRepository = TrackArtRepository(appContext, sidecarArtSync)
    val networkMonitor = NetworkMonitor(appContext)
    val playbackController = PlaybackController(appContext, preferences)
    val libraryRepository = LibraryRepository(
        context = appContext,
        preferences = preferences,
        scanner = scanner,
        storage = safStorage,
        trackArtRepository = trackArtRepository,
        playbackController = playbackController,
    )
    val recommendationEngine = RecommendationEngine()
    val appUpdateManager = AppUpdateManager(appContext, preferences, serverClient)
    val downloadManager = DownloadManager(
        context = appContext,
        preferences = preferences,
        server = serverClient,
        storage = safStorage,
        network = networkMonitor,
        sidecarArtSync = sidecarArtSync,
        trackArtRepository = trackArtRepository,
        onFinished = { libraryRepository.scan(showLoading = false) },
    )

    fun start() {
        playbackController.connect()
        // The playback service can resume while the library screen is not open.
        CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate).launch {
            combine(
                libraryRepository.tracks,
                playbackController.state.map { it.shuffle }.distinctUntilChanged(),
            ) { tracks, shuffle -> if (shuffle) tracks else emptyList() }
                .distinctUntilChanged()
                .collect { playbackController.setShufflePool(it) }
        }
        appUpdateManager.warmUp()
    }
}
