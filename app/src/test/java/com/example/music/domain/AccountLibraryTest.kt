package com.example.music.domain

import org.junit.Assert.*
import org.junit.Test

class AccountLibraryTest {
    @Test fun ownAndCommonDownloadsStaySeparateFromOtherAccounts() {
        assertTrue(visibleToAccount("common.mp3", "", emptySet()))
        assertFalse(visibleToAccount("common.mp3", "bob", emptySet()))
        assertTrue(visibleToAccount("common.mp3", "bob", setOf("common.mp3")))
        assertTrue(visibleToAccount("users/alice/song.mp3", "alice", emptySet()))
        assertFalse(visibleToAccount("users/alice/song.mp3", "bob", emptySet()))
        assertFalse(visibleToAccount("users/alice/song.mp3", "", emptySet()))
    }
    @Test fun grantsApplyOnlyToTheExactTrackAndRequireAnAccount() {
        val grants = setOf("users/alice/song.mp3")
        assertTrue(visibleToAccount("users/alice/song.mp3", "bob", grants))
        assertFalse(visibleToAccount("users/alice/other.mp3", "bob", grants))
        assertFalse(visibleToAccount("users/alice/song.mp3", "", grants))
    }
}
