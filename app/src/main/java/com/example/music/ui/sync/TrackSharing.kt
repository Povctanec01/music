package com.example.music.ui.sync

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.example.music.MusicApplication
import com.example.music.data.remote.AccountUser
import kotlinx.coroutines.launch

@Composable
fun TrackSharingDialog(path: String, onClose: () -> Unit) {
    val container = (LocalContext.current.applicationContext as MusicApplication).container
    val scope = rememberCoroutineScope()
    var users by remember { mutableStateOf<List<AccountUser>>(emptyList()) }
    var selected by remember { mutableStateOf<List<String>>(emptyList()) }
    var busy by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf("") }
    var baseUrl by remember { mutableStateOf("") }
    LaunchedEffect(path) {
        try {
            baseUrl = container.serverClient.pickEndpoint(container.preferences.lanUrlOnce(), container.preferences.tailscaleUrlOnce())?.baseUrl ?: error("Сервер недоступен")
            val result = container.serverClient.shares(baseUrl, path)
            users = result.users
            selected = result.selected
        } catch (e: Exception) { error = e.message ?: "Ошибка доступа" }
        finally { busy = false }
    }
    AlertDialog(onDismissRequest = onClose, title = { Text("Поделиться треком") }, text = {
        Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(path.substringAfterLast('/'))
            Text("Выберите, кто сможет слушать и скачивать. Снимите отметку, чтобы отозвать доступ.")
            if (!busy && error.isBlank() && users.isEmpty()) Text("Других пользователей пока нет")
            users.forEach { user -> Row {
                Checkbox(checked = user.id in selected, enabled = !busy, onCheckedChange = { checked -> selected = if (checked) selected + user.id else selected - user.id })
                Text(user.username, Modifier.padding(top = 12.dp))
            } }
            if (busy) LinearProgressIndicator()
            if (error.isNotBlank()) Text(error, color = MaterialTheme.colorScheme.error)
        }
    }, confirmButton = {
        TextButton(enabled = !busy && error.isBlank(), onClick = {
            scope.launch {
                busy = true
                try { container.serverClient.shares(baseUrl, path, selected); onClose() }
                catch (e: Exception) { error = e.message ?: "Не удалось сохранить доступ" }
                finally { busy = false }
            }
        }) { Text("Сохранить") }
    }, dismissButton = { TextButton(onClick = onClose) { Text("Закрыть") } })
}
