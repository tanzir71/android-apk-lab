# Pocket Server

> Turns a spare phone into a web host, file share and drop box.

Turns a spare Android phone into a small, always-on server for websites, file shares and drop boxes. Visitors connect straight to the phone over Wi-Fi, Tailscale or a Cloudflare domain, with no hosting bill and no Pocket Server cloud.

- Page: https://tanzir71.github.io/android-apk-lab/pocket-server/
- Package: `io.github.tanzir71.pocketserver`
- Version: 2.0.0 (build 2002)
- Status: Beta
- Runs on: Android 7.0 (API 24) or newer
- Internet permission: yes
- Signer: CN=Pocket Server, OU=Tanzir, O=tanziro.com, C=BD
- Signer SHA-256: `d7625ea2792bb72156ecc698c287553c0989c6669a04db8297d4df4e145dbf3a`

## Downloads

- arm64, 12.0 MB: https://github.com/tanzir71/pocket-server/releases/download/v2.0.0/pocket-server-2.0.0-arm64-v8a.apk  
  SHA-256 `6e3f481749910f8cabd8998fff32b7adac9cdd3477c86a712ba3ef8610778a27`
- armv7, 12.3 MB: https://github.com/tanzir71/pocket-server/releases/download/v2.0.0/pocket-server-2.0.0-armeabi-v7a.apk  
  SHA-256 `34575a69c9e1800bef0fe03084969706b22730bfe11b2faf3f0e43e5c0824b7a`
- x86_64, 13.0 MB: https://github.com/tanzir71/pocket-server/releases/download/v2.0.0/pocket-server-2.0.0-x86_64.apk  
  SHA-256 `d61b022606bfc2f0adffa6a16d76435466a2a795766344896897be1dc3602af8`
- x86, 12.5 MB: https://github.com/tanzir71/pocket-server/releases/download/v2.0.0/pocket-server-2.0.0-x86.apk  
  SHA-256 `1f7c4d49807d170278e8f14da2d560bf169748720b0aada5325b961c6e5a42d2`
- Universal, 42.0 MB: https://github.com/tanzir71/pocket-server/releases/download/v2.0.0/pocket-server-2.0.0-universal.apk  
  SHA-256 `995b24e0e44513ef5778c8b0b500cbb605216337b6c5f5c2bc786f318d3cc439`

## Permissions

- Local network devices (`ACCESS_LOCAL_NETWORK`): Lets devices on your Wi-Fi reach the sites and shares the phone serves.
- Show notifications (`POST_NOTIFICATIONS`): Shows that the server is running and who is connected.
- Ask to skip battery limits (`REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`): Asks Android not to stop the server while the screen is off.
- Change Wi-Fi state (`CHANGE_WIFI_STATE`)
- Internet (`INTERNET`)
- Keep a special task running (`FOREGROUND_SERVICE_SPECIAL_USE`)
- Keep the phone awake (`WAKE_LOCK`)
- Run while in use (`FOREGROUND_SERVICE`)
- See Wi-Fi status (`ACCESS_WIFI_STATE`)
- See network status (`ACCESS_NETWORK_STATE`)
- Start after restart (`RECEIVE_BOOT_COMPLETED`)

## Install

Recommended: Direct APK. Step by step: https://tanzir71.github.io/android-apk-lab/pocket-server/install/
