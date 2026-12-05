# SMS Wake-on-LAN

> Wakes a home PC when a keyword SMS arrives, without opening router ports.

Listens for an SMS that contains your secret keyword, then sends a Wake-on-LAN magic packet to a computer on the same network. The trigger arrives by text, so nothing on your router has to face the internet.

- Page: https://tanzir71.github.io/android-apk-lab/sms-wake-lan/
- Package: `com.smstowol.wakesms.sms_wake_lan`
- Version: 1.0.0 (build 1)
- Status: Experimental
- Runs on: Android 7.0 (API 24) or newer
- Internet permission: yes
- Signer: CN=Android Debug, O=Android, C=US
- Signer SHA-256: `14c1d844447b8280a8e4bc773401ac01f36ffb67aa137c3a19c18dff5ca097cd`
- Signed with an Android debug key.

## Downloads

- Universal, 48.7 MB: https://tanzir71.github.io/android-apk-lab/sms-wake-lan/assets/sms-wake-lan.apk  
  SHA-256 `6ae24e6f3564b9d0d85d02f71bb60437a89541e1c2ed0a2f90e9c3bf0454217f`

## Permissions

- See incoming SMS (`RECEIVE_SMS`): Checks each incoming text for your wake keyword. Other texts are ignored and not stored.
- Change network state (`CHANGE_NETWORK_STATE`)
- Internet (`INTERNET`)
- Keep the phone awake (`WAKE_LOCK`)
- See Wi-Fi status (`ACCESS_WIFI_STATE`)
- See network status (`ACCESS_NETWORK_STATE`)

## Install

Recommended: Obtainium. Step by step: https://tanzir71.github.io/android-apk-lab/sms-wake-lan/install/
