# Harkara

> Off-grid messages, errands, IOUs and maps for Dhaka, carried phone to phone.

An off-grid neighbourhood app for Dhaka: messages, errands, IOUs and maps that travel phone to phone, over internet relays when there is a connection and over Bluetooth, campus Wi-Fi, SMS or a QR code when there isn't. No server, no sign-up and no ads.

- Page: https://tanzir71.github.io/android-apk-lab/harkara/
- Package: `io.github.tanzir71.harkara`
- Version: 0.11.0 (build 1100)
- Status: Beta
- Runs on: Android 8.0 (API 26) or newer
- Internet permission: yes
- Signer: CN=Harkara, OU=Harkara, O=tanzir71, L=Dhaka, C=BD
- Signer SHA-256: `b1f7c2e3971e6c0767de07784938911a66a15f4185cd6bdfef96d2bbbc3bd1b7`

## Downloads

- arm64, 23.2 MB: https://github.com/tanzir71/harkara/releases/download/v0.11.0/harkara-0.11.0-arm64-v8a.apk  
  SHA-256 `79fa8dc9687b161578fbe1e57e834a6fd2d72df4bd4ca5820b80ac62f3d9d09d`
- armv7, 22.1 MB: https://github.com/tanzir71/harkara/releases/download/v0.11.0/harkara-0.11.0-armeabi-v7a.apk  
  SHA-256 `fe3414324201e93c5add7613139db29a6dfb3d9e58db47095252705c264f11b8`
- Universal, 46.9 MB: https://github.com/tanzir71/harkara/releases/download/v0.11.0/harkara-0.11.0-universal.apk  
  SHA-256 `551dc9bc0553a952694a19404e5550f429aa1e477aeaa90f801c03ec96e69fdd`

## Permissions

- See incoming SMS (`RECEIVE_SMS`): Asked for only if you turn on the volunteer SMS gateway, which relays Harkara texts for neighbours.
- Send SMS (`SEND_SMS`): Asked for only if you turn on Send SMS directly or the volunteer SMS gateway. Each text may cost money on your plan.
- Approximate location (`ACCESS_COARSE_LOCATION`): Picks your area channel when map features are on.
- Be visible to Bluetooth devices (`BLUETOOTH_ADVERTISE`): Lets nearby Harkara phones find yours for the mesh.
- Camera (`CAMERA`): Scans Harkara QR codes. No camera frames are saved.
- Connect to Bluetooth devices (`BLUETOOTH_CONNECT`): Passes messages to nearby Harkara phones over Bluetooth.
- Find Bluetooth devices (`BLUETOOTH_SCAN`): Finds nearby Harkara phones for the Bluetooth mesh. Declared as never used for location.
- Find nearby Wi-Fi devices (`NEARBY_WIFI_DEVICES`): Finds Harkara phones on the same Wi-Fi. Declared as never used for location.
- Microphone (`RECORD_AUDIO`): Records the voice notes you send in chats.
- Precise location (`ACCESS_FINE_LOCATION`): Places pins and area channels on the map when you turn map features on. On Android 11 and older, Bluetooth scanning needs it too.
- Show notifications (`POST_NOTIFICATIONS`): Tells you about new messages and that the mesh is running.
- Bluetooth (older Android) (`BLUETOOTH`)
- Bluetooth settings (older Android) (`BLUETOOTH_ADMIN`)
- Change Wi-Fi state (`CHANGE_WIFI_STATE`)
- Find devices on the same Wi-Fi (`CHANGE_WIFI_MULTICAST_STATE`)
- Internet (`INTERNET`)
- Keep a device connection running (`FOREGROUND_SERVICE_CONNECTED_DEVICE`)
- Keep a sync running (`FOREGROUND_SERVICE_DATA_SYNC`)
- Keep location running (`FOREGROUND_SERVICE_LOCATION`)
- Keep the phone awake (`WAKE_LOCK`)
- Run while in use (`FOREGROUND_SERVICE`)
- See Wi-Fi status (`ACCESS_WIFI_STATE`)
- See network status (`ACCESS_NETWORK_STATE`)
- Start after restart (`RECEIVE_BOOT_COMPLETED`)

## Install

Recommended: Obtainium. Step by step: https://tanzir71.github.io/android-apk-lab/harkara/install/
