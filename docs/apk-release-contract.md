# APK Release Contract

The website and Android app now read the latest APK metadata from `GET /api/releases/latest?repo=owner/repo`.

## GitHub release requirements

- Repository must be public.
- The latest release must include one `.apk` asset.
- The release tag must use the format `v<versionName>+<versionCode>`.

Example:

- `v1.0+1`
- `v1.1.0+2`

## Normalized metadata

The Orange Pi server returns:

- `repo`
- `tagName`
- `releaseName`
- `versionName`
- `versionCode`
- `publishedAt`
- `body`
- `apkUrl`
- `apkFileName`
- `htmlUrl`

## Notes

- `versionCode` is parsed from the numeric part after `+` in the tag.
- Android update checks require a valid `versionCode`; otherwise the app can only report that the release metadata is incomplete.
- The installed app and downloaded APK must be signed with the same key for update-in-place to succeed.

## Release signing

Starting with 1.2.0 (47), releases use the permanent `music-release` key in `.signing/music-release.p12`. Keep `.signing/signing.properties` (containing `storePassword`) together with the keystore in a protected backup. Both files are local and excluded from Git. To restore release signing on a new computer, copy both files into `.signing/` at the project root and build the release APK.

Users upgrading from 1.1.3 or an earlier release signed with the former key need to reinstall once. Android removes the old application's private local data when it is uninstalled. Subsequent releases must reuse the permanent key and increment `versionCode`.
