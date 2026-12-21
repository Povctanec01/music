package com.example.music

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.music.data.remote.ServerClient
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.flow.first
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

/** Run only with the disposable Python accounts fixture, never against a user's server. */
@RunWith(AndroidJUnit4::class)
class AccountServerIntegrationTest {
    @Test fun favoritesAndListeningHistoryAreSeparateForEachAccount() = runBlocking {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val prefs = (context.applicationContext as MusicApplication).container.preferences
        val id = "account-test-${System.currentTimeMillis()}"
        try {
            prefs.setAccount("test-a", "Alice", "$id-a")
            prefs.toggleFavorite("common.mp3")
            prefs.recordTrackStart("common.mp3")
            prefs.setAccount("test-b", "Bob", "$id-b")
            assertTrue(prefs.favorites.first().isEmpty())
            assertTrue(prefs.listeningBehavior.first().isEmpty())
            prefs.setAccount("test-a", "Alice", "$id-a")
            assertTrue("common.mp3" in prefs.favorites.first())
            assertEquals(1, prefs.listeningBehavior.first().getValue("common.mp3").playCount)
        } finally { prefs.setAccount("", "") }
    }

    @Test fun realAndroidClientRegistersUploadsSharesRevokesAndLogsOut() = runBlocking {
        val base = InstrumentationRegistry.getArguments().getString("accountTestServer") ?: error("Disposable accountTestServer required")
        check(base == "http://10.0.2.2:8780")
        val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }
        val guest = ServerClient(json)
        val guestFiles = guest.library(base)
        assertTrue(guestFiles.any { it.path == "Common.wav" })
        assertTrue(guestFiles.none { it.path.startsWith("users/") })
        guest.downloadCall(base, "Common.wav", 4).execute().use { assertEquals(206, it.code) }
        var aliceToken = ""
        var bobToken = ""
        val alice = ServerClient(json) { aliceToken }
        val bob = ServerClient(json) { bobToken }
        val suffix = System.currentTimeMillis().toString()
        val a = alice.account(base, "register", "mobile_a_$suffix", "test-password-123")
        val b = bob.account(base, "register", "mobile_b_$suffix", "test-password-123")
        aliceToken = a.token
        bobToken = b.token
        alice.upload(base, "", "mobile.wav", pcmWav(2), "audio/wav")
        val mine = alice.library(base).first { it.path.startsWith("users/${a.user!!.id}/") }
        assertEquals("mine", mine.access)
        guest.downloadCall(base, mine.path, 0).execute().use { assertEquals(404, it.code) }
        assertFalse(bob.library(base).any { it.path == mine.path })
        bob.downloadCall(base, mine.path, 0).execute().use { assertEquals(404, it.code) }
        alice.shares(base, mine.path, listOf(b.user!!.id))
        assertEquals("shared", bob.library(base).first { it.path == mine.path }.access)
        bob.downloadCall(base, mine.path, 4).execute().use {
            assertEquals(206, it.code)
            assertNotNull(it.header("Content-Range"))
        }
        alice.shares(base, mine.path, emptyList())
        bob.downloadCall(base, mine.path, 0).execute().use { assertEquals(404, it.code) }
        alice.account(base, "logout")
        assertTrue(runCatching { alice.library(base) }.isFailure)
        bob.account(base, "logout")
        Unit
    }
}
