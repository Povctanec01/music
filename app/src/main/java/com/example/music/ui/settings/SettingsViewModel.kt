package com.example.music.ui.settings

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.example.music.MusicApplication
import com.example.music.data.update.AppUpdateState
import com.example.music.domain.model.DownloadNetworkMode
import com.example.music.domain.model.GroupMode
import com.example.music.ui.sync.label
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

data class SettingsUiState(
    val apiToken: String = "",
    val folderUri: String? = null,
    val lanUrl: String = "",
    val tailscaleUrl: String = "",
    val githubRepo: String = "",
    val networkMode: DownloadNetworkMode = DownloadNetworkMode.WIFI_ONLY,
    val groupModeOrder: List<GroupMode> = GroupMode.entries.toList(),
    val checking: Boolean = false,
    val checkResult: String? = null,
)

private data class SettingsCore(
    val folderUri: String?,
    val lanUrl: String,
    val tailscaleUrl: String,
    val githubRepo: String,
    val networkMode: DownloadNetworkMode,
    val groupModeOrder: List<GroupMode>,
    val apiToken: String = "",
)

class SettingsViewModel(application: Application) : AndroidViewModel(application) {
    private val container = (application as MusicApplication).container
    private val preferences = container.preferences
    private val library = container.libraryRepository
    private val server = container.serverClient
    val updateState: StateFlow<AppUpdateState> = container.appUpdateManager.state

    private val checking = MutableStateFlow(false)
    private val checkResult = MutableStateFlow<String?>(null)

    private val coreBase: StateFlow<SettingsCore> =
        combine(
            preferences.folderUri,
            preferences.lanUrl,
            preferences.tailscaleUrl,
            preferences.githubRepo,
            preferences.downloadNetworkMode,
        ) { folderUri, lanUrl, tailscaleUrl, githubRepo, networkMode ->
            SettingsCore(
                folderUri = folderUri,
                lanUrl = lanUrl,
                tailscaleUrl = tailscaleUrl,
                githubRepo = githubRepo,
                networkMode = networkMode,
                groupModeOrder = GroupMode.entries.toList(), // replaced below
            )
        }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), SettingsCore(
            folderUri = null,
            lanUrl = "",
            tailscaleUrl = "",
            githubRepo = "",
            networkMode = DownloadNetworkMode.WIFI_ONLY,
            groupModeOrder = GroupMode.entries.toList(),
        ))

    private val coreWithOrder = combine(coreBase, preferences.groupModeOrder, preferences.serverToken) { core, order, token ->
        core.copy(groupModeOrder = order, apiToken = token)
    }

    val uiState: StateFlow<SettingsUiState> = combine(coreWithOrder, checking, checkResult) { core, isChecking, result ->
        SettingsUiState(
            apiToken = core.apiToken,
            folderUri = core.folderUri,
            lanUrl = core.lanUrl,
            tailscaleUrl = core.tailscaleUrl,
            githubRepo = core.githubRepo,
            networkMode = core.networkMode,
            groupModeOrder = core.groupModeOrder,
            checking = isChecking,
            checkResult = result,
        )
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), SettingsUiState())

    fun selectFolder(uri: Uri) {
        viewModelScope.launch {
            runCatching { library.setFolder(uri) }
                .onFailure { checkResult.value = it.message ?: "Нет доступа к выбранной папке" }
        }
    }

    val accountName = preferences.accountName.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), "")
    val accountBusy = MutableStateFlow(false)
    val accountMessage = MutableStateFlow("")
    fun signIn(username: String, password: String, register: Boolean) {
        if (accountBusy.value) return
        viewModelScope.launch {
            accountBusy.value = true
            accountMessage.value = ""
            try {
                val endpoint = server.pickEndpoint(preferences.lanUrlOnce(), preferences.tailscaleUrlOnce()) ?: error("Сервер недоступен")
                val result = server.account(endpoint.baseUrl, if (register) "register" else "login", username, password)
                container.downloadManager.cancel()
                container.playbackController.clearQueue()
                preferences.setAccount(result.token, result.user?.username.orEmpty(), result.user?.id.orEmpty())
                val files = server.library(endpoint.baseUrl)
                preferences.rememberAccess(result.token, files.map { it.path })
                accountMessage.value = "Вход выполнен"
            } catch (e: Exception) { accountMessage.value = e.message ?: "Ошибка входа" }
            finally { accountBusy.value = false }
        }
    }
    fun signOut() {
        if (accountBusy.value) return
        viewModelScope.launch {
            accountBusy.value = true
            try {
                val endpoint = server.pickEndpoint(preferences.lanUrlOnce(), preferences.tailscaleUrlOnce()) ?: error("Сервер недоступен")
                server.account(endpoint.baseUrl, "logout")
                container.downloadManager.cancel()
                container.playbackController.clearQueue()
                preferences.setAccount("", "")
                accountMessage.value = "Вы вышли из аккаунта"
            } catch (e: Exception) { accountMessage.value = e.message ?: "Ошибка выхода" }
            finally { accountBusy.value = false }
        }
    }

    fun setServerToken(token: String) { viewModelScope.launch { preferences.setServerToken(token) } }

    fun setLanUrl(url: String) {
        viewModelScope.launch { preferences.setLanUrl(url) }
    }

    fun setTailscaleUrl(url: String) {
        viewModelScope.launch { preferences.setTailscaleUrl(url) }
    }

    fun setNetworkMode(mode: DownloadNetworkMode) {
        viewModelScope.launch { preferences.setNetworkMode(mode) }
    }

    fun setGithubRepo(repo: String) {
        viewModelScope.launch {
            preferences.setGithubRepo(repo)
            container.appUpdateManager.refreshRepo(repo)
        }
    }

    fun checkConnection(lanUrl: String, tailscaleUrl: String) {
        viewModelScope.launch {
            checking.value = true
            checkResult.value = null
            preferences.setLanUrl(lanUrl)
            preferences.setTailscaleUrl(tailscaleUrl)
            val endpoint = server.pickEndpoint(lanUrl, tailscaleUrl)
            checkResult.value = if (endpoint == null) {
                "Сервер недоступен и по LAN, и по Tailscale"
            } else {
                "Доступен: ${endpoint.channel.label()} — ${endpoint.baseUrl}"
            }
            checking.value = false
        }
    }

    fun checkForUpdates() {
        viewModelScope.launch { container.appUpdateManager.checkForUpdates() }
    }

    fun downloadAndInstallUpdate() {
        viewModelScope.launch { container.appUpdateManager.downloadAndInstall() }
    }

    fun setGroupModeOrder(order: List<GroupMode>) {
        viewModelScope.launch { preferences.setGroupModeOrder(order) }
    }

    fun restoreLastDeleted() {
        viewModelScope.launch {
            checkResult.value = if (library.undoDelete()) "Трек восстановлен" else "Нет доступного трека для восстановления или имя уже занято"
        }
    }
}
