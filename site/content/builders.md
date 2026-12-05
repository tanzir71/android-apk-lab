<!-- Decisions on /builders/. One "## " heading per card, in order. Static text: no counts or sizes here; the page computes those. -->

## Move the debug-signed apps to release keys

Most apps here are still at their first version, so few people would need to reinstall. APK Signature Scheme v3 key rotation can carry existing installs over on Android 9 and newer.

## Pick a Google account type

Full distribution costs a one-time $25 with government ID and has no install limit. The limited account is free and needs no ID, but is capped at 50 opted-in devices, which doesn't fit a public catalog.

## Rename SMS Geolocate first

Package names under com.example are the Flutter template default and the most likely to collide. Registration ties a package name to one key, so rename before registering.

## Keep a route that needs no registration

ADB installs are exempt, so the USB route keeps working even if you choose not to register. F-Droid's position is that developers shouldn't have to register.
