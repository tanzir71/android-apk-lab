# PocketCRM

> Contacts, calls and texts become relationship timelines, with scheduled SMS.

A private relationship manager for Android. It logs calls and SMS per person automatically, lets you add a note seconds after a call or visit, reminds you to follow up, and sends scheduled and bulk personalised SMS from your own SIM. It has no internet permission, so nothing leaves the phone.

- Page: https://tanzir71.github.io/android-apk-lab/pocket-crm/
- Package: `com.pocketcrm.pocket_crm`
- Version: 2.0.0 (build 200)
- Status: Beta
- Runs on: Android 7.0 (API 24) or newer
- Internet permission: no
- Signer: CN=PocketCRM, OU=Mobile, O=PocketCRM, L=Local, ST=Local, C=US
- Signer SHA-256: `a95afb89926aabf96904be21dd77f7fefec3e1c5df89fe8d4482cd35e04b5a14`

## Downloads

- Universal, 72.3 MB: https://github.com/tanzir71/git-pocket-crm/releases/download/v2.0.0/PocketCRM.apk  
  SHA-256 `4351d91f91f5549ea8150d2139b83002d05780e6c10133b46b08dc1050778170`

## Permissions

- Read your SMS (`READ_SMS`): Adds your texts to each person's timeline. With no internet permission, they can't leave the phone.
- Send SMS (`SEND_SMS`): Sends the scheduled and bulk messages you write, from your own SIM. Each text may cost money on your plan.
- Approximate location (`ACCESS_COARSE_LOCATION`): Adds an approximate place to a visit note when you ask for it.
- Audio files (`READ_MEDIA_AUDIO`): Attaches audio files you pick to a person's timeline.
- Files (older Android) (`READ_EXTERNAL_STORAGE`): Attaches files you pick on Android 12 and older.
- Photos (`READ_MEDIA_IMAGES`): Attaches photos and screenshots you pick to a person's timeline.
- Read your call history (`READ_CALL_LOG`): Adds incoming, outgoing and missed calls to each person's timeline.
- Read your contacts (`READ_CONTACTS`): Builds the people list from your contacts.
- See phone status (`READ_PHONE_STATE`): Notices when a call ends, so it can offer to add a note.
- Show notifications (`POST_NOTIFICATIONS`): Reminds you about follow-ups, with Done and Tomorrow actions.
- Videos (`READ_MEDIA_VIDEO`): Attaches videos you pick to a person's timeline.
- Exact alarms (`SCHEDULE_EXACT_ALARM`): Sends scheduled messages and reminders at the minute you set.
- Ask to skip battery limits (`REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`): Asks Android not to delay scheduled messages in battery saver.
- Keep a sync running (`FOREGROUND_SERVICE_DATA_SYNC`)
- Keep the phone awake (`WAKE_LOCK`)
- Run while in use (`FOREGROUND_SERVICE`)
- See network status (`ACCESS_NETWORK_STATE`)
- Start after restart (`RECEIVE_BOOT_COMPLETED`)
- Vibrate (`VIBRATE`)

## Install

Recommended: Obtainium. Step by step: https://tanzir71.github.io/android-apk-lab/pocket-crm/install/
