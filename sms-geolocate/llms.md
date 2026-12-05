# SMS Geolocate

> Texts your location to trusted contacts on a schedule or when signal drops.

Sends your location by SMS to the contacts you trust, on a schedule or when Wi-Fi or mobile data drops. No account and no server, so it keeps working where only texts get through.

- Page: https://tanzir71.github.io/android-apk-lab/sms-geolocate/
- Package: `com.example.sms_geolocate`
- Version: 1.0.0 (build 1)
- Status: Experimental
- Runs on: Android 7.0 (API 24) or newer
- Internet permission: yes
- Signer: CN=Android Debug, O=Android, C=US
- Signer SHA-256: `14c1d844447b8280a8e4bc773401ac01f36ffb67aa137c3a19c18dff5ca097cd`
- Signed with an Android debug key.

## Downloads

- Universal, 52.0 MB: https://tanzir71.github.io/android-apk-lab/sms-geolocate/assets/sms-geolocate.apk  
  SHA-256 `4b07b31c1637c439ae11e0ea9aad32aed20eaca2d187d826634657ec758f5b3c`

## Permissions

- Location while closed (`ACCESS_BACKGROUND_LOCATION`): Lets scheduled and signal-loss texts include your position while the app is closed.
- Send SMS (`SEND_SMS`): Sends the location texts to your active trusted contacts. Each text may cost money on your plan.
- Approximate location (`ACCESS_COARSE_LOCATION`): Falls back to an approximate position when GPS has no fix.
- Precise location (`ACCESS_FINE_LOCATION`): Puts your precise position in the text.
- See phone status (`READ_PHONE_STATE`): Notices when mobile data or signal drops, which can trigger a text.
- Show notifications (`POST_NOTIFICATIONS`): Shows that location sharing is active.
- Exact alarms (`SCHEDULE_EXACT_ALARM`): Wakes the app at the times you scheduled.
- Ask to skip battery limits (`REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`): Asks Android not to stop the service while it waits for a trigger.
- Internet (`INTERNET`)
- Keep location running (`FOREGROUND_SERVICE_LOCATION`)
- Keep the phone awake (`WAKE_LOCK`)
- Run while in use (`FOREGROUND_SERVICE`)
- See Wi-Fi status (`ACCESS_WIFI_STATE`)
- See network status (`ACCESS_NETWORK_STATE`)
- Start after restart (`RECEIVE_BOOT_COMPLETED`)

## Install

Recommended: Direct APK. Step by step: https://tanzir71.github.io/android-apk-lab/sms-geolocate/install/
