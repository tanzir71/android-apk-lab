# MemoryOS

> Ties calls, texts and meetings into threads on your phone, and learns what's due next.

Ties calls, messages, emails, meetings, orders and payments into threads you can look back on, and learns repeating cycles such as bills and recharges so it can tell you what is due next. Everything is worked out and stored on the phone. There is no server, no account and no cloud sync.

- Page: https://tanzir71.github.io/android-apk-lab/memoryos/
- Package: `com.memoryos.memoryos`
- Version: 2.0.0 (build 2)
- Status: Experimental
- Runs on: Android 7.0 (API 24) or newer
- Internet permission: no
- Signer: CN=Android Debug, O=Android, C=US
- Signer SHA-256: `14c1d844447b8280a8e4bc773401ac01f36ffb67aa137c3a19c18dff5ca097cd`
- Signed with an Android debug key.

## Downloads

- Universal, 61.4 MB: https://github.com/tanzir71/memoryOS/releases/download/v2.0.0/app-release.apk  
  SHA-256 `0177cefb7ef74f3bffe54d1a903c59060ff19201ab02dc70cd44a49da5c71a45`

## Permissions

- Location while closed (`ACCESS_BACKGROUND_LOCATION`): Kept for the optional Places source, which is off by default. Never requested until you turn Places on.
- Read your SMS (`READ_SMS`): Imports the stored SMS you choose, for bills, recharges and personal texts. One-time codes are never kept.
- Approximate location (`ACCESS_COARSE_LOCATION`): Kept for the optional Places source, which is off by default. Never requested until you turn Places on.
- Connect to Bluetooth devices (`BLUETOOTH_CONNECT`): Declared in the 2.0.0 manifest. No source in What MemoryOS sees uses it yet.
- Find Bluetooth devices (`BLUETOOTH_SCAN`): Declared in the 2.0.0 manifest. No source in What MemoryOS sees uses it yet.
- Microphone (`RECORD_AUDIO`): Records the voice notes you start yourself.
- Precise location (`ACCESS_FINE_LOCATION`): Kept for the optional Places source, which is off by default. Never requested until you turn Places on.
- Read your calendar (`READ_CALENDAR`): Links calendar events and guests into threads. It never edits or creates events.
- Read your call history (`READ_CALL_LOG`): Reads call times and length to build threads and weekly call rhythms. It never records or listens to calls.
- Read your contacts (`READ_CONTACTS`): Matches numbers and senders to the names in your contacts.
- Show notifications (`POST_NOTIFICATIONS`): Tells you when something you track is due.
- Read your notifications (`BIND_NOTIFICATION_LISTENER_SERVICE`): Reads notifications from the apps you choose, such as chats, email and orders. It never opens those apps or reads inside them.
- Ask to skip battery limits (`REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`): Asks Android not to stop the notification reader in the background.
- Bluetooth (older Android) (`BLUETOOTH`)
- Finish a short task (`FOREGROUND_SERVICE_SHORT_SERVICE`)
- Keep the phone awake (`WAKE_LOCK`)
- Run while in use (`FOREGROUND_SERVICE`)
- See network status (`ACCESS_NETWORK_STATE`)
- Start after restart (`RECEIVE_BOOT_COMPLETED`)

## Install

Recommended: Obtainium. Step by step: https://tanzir71.github.io/android-apk-lab/memoryos/install/
