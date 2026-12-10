package com.example.music.domain

/** Local downloads use the same path ownership rules as the server. */
fun visibleToAccount(path: String, accountId: String, granted: Set<String>): Boolean =
    !path.startsWith("users/") || (accountId.isNotBlank() &&
        (path.split('/').getOrNull(1) == accountId || path in granted))
